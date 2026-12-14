from django.db import transaction
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from products.models import Product
from products.serializers import (
    ProductSerializer,
    QuantityOperationSerializer,
    StockCheckResponseSerializer,
)


class ProductViewSet(viewsets.ModelViewSet):
    """
    API ViewSet quản lý sản phẩm trong Dịch vụ Sản phẩm (Product Service - Port 8001).
    Cung cấp các endpoints CRUD sản phẩm và kiểm tra / cập nhật số lượng tồn kho.
    """
    queryset = Product.objects.all()
    serializer_class = ProductSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        active_param = self.request.query_params.get("active")
        if active_param is not None:
            if active_param.lower() in ("true", "1"):
                queryset = queryset.filter(is_active=True)
            elif active_param.lower() in ("false", "0"):
                queryset = queryset.filter(is_active=False)
        return queryset

    @extend_schema(
        summary="Cập nhật sản phẩm (hỗ trợ cập nhật riêng stock_quantity)",
        description=(
            "Cho phép cập nhật toàn bộ thông tin sản phẩm hoặc chỉ gửi "
            '{"stock_quantity": <số lượng còn lại>} sau khi khách đặt hàng.'
        ),
        request=ProductSerializer,
        responses=ProductSerializer,
    )
    def update(self, request, *args, **kwargs):
        # Cho phép PUT nhận partial payload (vd: chỉ gửi {"stock_quantity": 8})
        # để hỗ trợ trực tiếp quy trình PUT /products/:id cập nhật lại số lượng tồn kho.
        kwargs["partial"] = True
        return super().update(request, *args, **kwargs)

    @extend_schema(
        summary="Kiểm tra tồn kho sản phẩm",
        parameters=[
            OpenApiParameter(
                name="quantity",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Số lượng cần kiểm tra (mặc định 1)",
                required=False,
            )
        ],
        responses=StockCheckResponseSerializer,
    )
    @action(detail=True, methods=["get"], url_path="check-stock")
    def check_stock(self, request, pk=None):
        """
        Endpoint kiểm tra số lượng tồn kho của một sản phẩm.
        Query param: ?quantity=N (mặc định là 1)
        Được gọi bởi Dịch vụ Quản lý Đơn hàng (Order Service) trước khi tạo hoặc cập nhật đơn.
        """
        product = self.get_object()
        quantity_raw = request.query_params.get("quantity", 1)
        try:
            quantity = int(quantity_raw)
            if quantity <= 0:
                return Response(
                    {"error": "Số lượng yêu cầu kiểm tra phải lớn hơn 0."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        except (ValueError, TypeError):
            return Response(
                {"error": "Tham số quantity không hợp lệ (phải là số nguyên)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        is_available = product.check_availability(quantity)
        message = (
            f"Còn hàng. Tồn kho hiện có {product.stock_quantity} sản phẩm."
            if is_available
            else f"Không đủ hàng. Tồn kho hiện chỉ có {product.stock_quantity} sản phẩm, yêu cầu {quantity}."
        )

        response_data = {
            "product_id": product.id,
            "name": product.name,
            "sku": product.sku,
            "price": product.price,
            "cost_price": product.cost_price,
            "requested_quantity": quantity,
            "current_stock": product.stock_quantity,
            "is_available": is_available,
            "message": message,
        }
        serializer = StockCheckResponseSerializer(response_data)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Trừ số lượng tồn kho",
        request=QuantityOperationSerializer,
    )
    @action(detail=True, methods=["post"], url_path="reduce-stock")
    def reduce_stock(self, request, pk=None):
        """
        Endpoint trừ số lượng tồn kho khi đơn hàng được tạo hoặc thêm sản phẩm.
        Khóa bản ghi (select_for_update) để đảm bảo an toàn đồng thời (Concurrency safe).
        """
        serializer = QuantityOperationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quantity = serializer.validated_data["quantity"]

        with transaction.atomic():
            product = Product.objects.select_for_update().filter(pk=pk).first()
            if not product:
                return Response(
                    {"error": "Sản phẩm không tồn tại."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            if not product.is_active:
                return Response(
                    {"error": f"Sản phẩm '{product.name}' hiện đã ngừng kinh doanh."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if product.stock_quantity < quantity:
                return Response(
                    {
                        "error": (
                            f"Không đủ tồn kho cho sản phẩm '{product.name}'. "
                            f"Hiện còn: {product.stock_quantity}, Yêu cầu: {quantity}."
                        ),
                        "current_stock": product.stock_quantity,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            product.stock_quantity -= quantity
            product.save(update_fields=["stock_quantity", "updated_at"])

        return Response(
            {
                "success": True,
                "product_id": product.id,
                "name": product.name,
                "reduced_quantity": quantity,
                "remaining_stock": product.stock_quantity,
                "message": f"Đã trừ {quantity} sản phẩm thành công.",
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        summary="Hoàn trả số lượng tồn kho",
        request=QuantityOperationSerializer,
    )
    @action(detail=True, methods=["post"], url_path="restore-stock")
    def restore_stock(self, request, pk=None):
        """
        Endpoint hoàn trả số lượng tồn kho khi hủy đơn hàng hoặc xóa/giảm sản phẩm trong đơn.
        """
        serializer = QuantityOperationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quantity = serializer.validated_data["quantity"]

        with transaction.atomic():
            product = Product.objects.select_for_update().filter(pk=pk).first()
            if not product:
                return Response(
                    {"error": "Sản phẩm không tồn tại."},
                    status=status.HTTP_404_NOT_FOUND,
                )

            product.stock_quantity += quantity
            product.save(update_fields=["stock_quantity", "updated_at"])

        return Response(
            {
                "success": True,
                "product_id": product.id,
                "name": product.name,
                "restored_quantity": quantity,
                "current_stock": product.stock_quantity,
                "message": f"Đã hoàn trả {quantity} sản phẩm vào kho thành công.",
            },
            status=status.HTTP_200_OK,
        )
