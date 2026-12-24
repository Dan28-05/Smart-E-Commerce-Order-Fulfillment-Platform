import logging
from decimal import Decimal
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from orders.client import ProductServiceClient, ProductServiceError
from orders.models import Order, OrderItem, OrderStatus, PaymentStatus, ShippingStatus
from orders.serializers import (
    OrderCreateSerializer,
    OrderItemCreateInputSerializer,
    OrderItemSerializer,
    OrderItemUpdateInputSerializer,
    OrderSerializer,
    OrderStatusUpdateSerializer,
    OrderUpdateSerializer,
    StandaloneOrderItemEntrySerializer,
    StandaloneOrderItemsCreateSerializer,
)


logger = logging.getLogger(__name__)


class OrderListCreateApiView(APIView):
    """
    API xem danh sách đơn hàng và tạo đơn hàng mới (Order Service - Port 8002).
    - Nếu gửi kèm `items` (luồng cũ /api/orders/): tự động gọi Product Service kiểm tra & trừ kho.
    - Nếu chỉ gửi `customer_name`, `customer_email` (luồng quy trình mới POST /orders): tạo đơn trống,
      sau đó client gọi POST /order_items và PUT /products/:id.
    """

    @extend_schema(
        summary="Danh sách đơn hàng",
        parameters=[
            OpenApiParameter("status", str, description="Lọc theo trạng thái (PENDING, COMPLETED, CANCELLED, ...)"),
            OpenApiParameter("q", str, description="Tìm kiếm theo mã đơn, tên hoặc SĐT khách hàng"),
        ],
        responses=OrderSerializer(many=True),
    )
    def get(self, request):
        queryset = Order.objects.all().prefetch_related("items")
        status_param = request.query_params.get("status")
        if status_param:
            queryset = queryset.filter(status=status_param.upper())

        search_query = request.query_params.get("q")
        if search_query:
            queryset = queryset.filter(
                order_code__icontains=search_query
            ) | queryset.filter(
                customer_name__icontains=search_query
            ) | queryset.filter(
                customer_phone__icontains=search_query
            )

        serializer = OrderSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Tạo đơn hàng mới",
        request=OrderCreateSerializer,
        responses={201: OrderSerializer},
        examples=[
            OpenApiExample(
                "Tạo đơn và trừ kho qua Order Service",
                value={
                    "customer_name": "Nguyễn Văn An",
                    "customer_email": "an.nguyen@example.com",
                    "items": [{"product_id": 1, "quantity": 2}],
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request):
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        items_input = data.get("items", [])
        client = ProductServiceClient()

        # Bước 1: Kiểm tra tồn kho tất cả sản phẩm qua Product Service (nếu có truyền items)
        verified_products = []
        if items_input:
            try:
                for item in items_input:
                    p_id = item["product_id"]
                    p_qty = item["quantity"]
                    stock_data = client.check_stock(product_id=p_id, quantity=p_qty)
                    verified_products.append({
                        "product_id": p_id,
                        "quantity": p_qty,
                        "name": stock_data["name"],
                        "price": Decimal(str(stock_data["price"])),
                        "cost_price": Decimal(str(stock_data.get("cost_price", "0.00"))),
                    })
            except ProductServiceError as e:
                return Response(
                    {"error": f"Không thể tạo đơn hàng: {e.message}"},
                    status=e.status_code,
                )

        # Bước 2: Tạo đơn hàng (và trừ kho nếu có items gửi trực tiếp)
        reduced_items = []
        try:
            with transaction.atomic():
                order = Order.objects.create(
                    customer_name=data["customer_name"],
                    customer_email=data["customer_email"],
                    customer_phone=data.get("customer_phone", ""),
                    shipping_address=data.get("shipping_address", ""),
                    notes=data.get("notes", ""),
                    status=OrderStatus.PENDING,
                )

                for p in verified_products:
                    client.reduce_stock(p["product_id"], p["quantity"])
                    reduced_items.append((p["product_id"], p["quantity"]))

                    OrderItem.objects.create(
                        order=order,
                        product_id=p["product_id"],
                        product_name=p["name"],
                        unit_price=p["price"],
                        unit_cost=p["cost_price"],
                        quantity=p["quantity"],
                    )

                if verified_products:
                    order.recalculate_total()

        except Exception as exc:
            failed_restores = []
            for p_id, qty in reversed(reduced_items):
                try:
                    client.restore_stock(p_id, qty)
                except Exception:
                    logger.exception("Không thể hoàn kho sau lỗi tạo đơn: product_id=%s quantity=%s", p_id, qty)
                    failed_restores.append({"product_id": p_id, "quantity": qty})
            if failed_restores:
                return Response(
                    {
                        "error": "Tạo đơn thất bại và chưa hoàn kho được cho một số sản phẩm.",
                        "failed_restores": failed_restores,
                    },
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            if isinstance(exc, ProductServiceError):
                return Response(
                    {"error": f"Không thể tạo đơn hàng: {exc.message}"},
                    status=exc.status_code,
                )
            logger.exception("Không thể lưu đơn hàng.")
            return Response(
                {"error": "Không thể lưu đơn hàng."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderDetailApiView(APIView):
    """
    API xem chi tiết, cập nhật (bao gồm cập nhật trạng thái 'completed' sau thanh toán & vận chuyển) và xóa đơn hàng.
    """

    @extend_schema(summary="Xem chi tiết đơn hàng", responses=OrderSerializer)
    def get(self, request, order_id):
        order = get_object_or_404(Order.objects.prefetch_related("items"), pk=order_id)
        return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Cập nhật đơn hàng / trạng thái đơn hàng",
        description=(
            'Hỗ trợ cập nhật trạng thái đơn hàng khi hoàn thành thanh toán và vận chuyển '
            '(ví dụ: {"status": "completed"}) hoặc chỉnh sửa thông tin đơn hàng.'
        ),
        request=OrderUpdateSerializer,
        responses=OrderSerializer,
        examples=[
            OpenApiExample(
                "Hoàn thành thanh toán & vận chuyển",
                value={"status": "completed"},
                request_only=True,
            ),
        ],
    )
    def put(self, request, order_id):
        order = get_object_or_404(Order.objects.prefetch_related("items"), pk=order_id)
        old_status = order.status

        serializer = OrderUpdateSerializer(order, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        validated = serializer.validated_data
        new_status = validated.get("status", old_status)

        if old_status == OrderStatus.CANCELLED and new_status != OrderStatus.CANCELLED:
            return Response(
                {"error": "Không thể thay đổi trạng thái của đơn hàng đã hủy."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Nếu chuyển sang CANCELLED từ trạng thái chưa hủy: hoàn tồn kho về Product Service
        if new_status == OrderStatus.CANCELLED and old_status != OrderStatus.CANCELLED:
            client = ProductServiceClient()
            for item in order.items.all():
                try:
                    client.restore_stock(item.product_id, item.quantity)
                except ProductServiceError as e:
                    return Response(
                        {"error": f"Không thể hoàn tồn kho cho sản phẩm {item.product_name}: {e.message}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

        updated_order = serializer.save()

        # Tự động đồng bộ trạng thái thanh toán & vận chuyển khi đơn hàng chuyển sang COMPLETED
        update_fields = []
        if new_status == OrderStatus.COMPLETED:
            if "payment_status" not in validated and updated_order.payment_status != PaymentStatus.PAID:
                updated_order.payment_status = PaymentStatus.PAID
                update_fields.append("payment_status")
            if "shipping_status" not in validated and updated_order.shipping_status != ShippingStatus.DELIVERED:
                updated_order.shipping_status = ShippingStatus.DELIVERED
                update_fields.append("shipping_status")
        if update_fields:
            update_fields.append("updated_at")
            updated_order.save(update_fields=update_fields)

        return Response(OrderSerializer(updated_order).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Cập nhật một phần thông tin / trạng thái đơn hàng",
        request=OrderUpdateSerializer,
        responses=OrderSerializer,
    )
    def patch(self, request, order_id):
        return self.put(request, order_id)

    @extend_schema(summary="Xóa đơn hàng (tự động hoàn kho nếu chưa hủy)", responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, order_id):
        """
        Xóa đơn hàng: Nếu đơn hàng chưa hủy, tự động hoàn trả tồn kho về Product Service.
        """
        order = get_object_or_404(Order.objects.prefetch_related("items"), pk=order_id)
        client = ProductServiceClient()

        if order.status != OrderStatus.CANCELLED:
            for item in order.items.all():
                try:
                    client.restore_stock(item.product_id, item.quantity)
                except Exception:
                    pass

        order.delete()
        return Response(
            {"message": f"Đơn hàng #{order_id} đã được xóa thành công và hoàn trả kho nếu áp dụng."},
            status=status.HTTP_200_OK,
        )


class StandaloneOrderItemApiView(APIView):
    """
    API quản lý mặt hàng của đơn hàng theo quy trình chuẩn:
    - GET /order_items (?order_id=X): Xem danh sách sản phẩm trong đơn.
    - POST /order_items: Thêm sản phẩm (hoặc danh sách sản phẩm) vào đơn hàng với
      {order_id, product_id, quantity, unit_price}.
      Lưu ý: Endpoint này KHÔNG tự động trừ kho trên Product Service để tránh trừ kho 2 lần
      khi Client gọi tiếp bước PUT localhost:8001/products/<id>.
    """

    @extend_schema(
        summary="Danh sách các sản phẩm đã đặt (order_items)",
        parameters=[
            OpenApiParameter("order_id", int, description="Lọc theo ID đơn hàng"),
        ],
        responses=OrderItemSerializer(many=True),
    )
    def get(self, request):
        queryset = OrderItem.objects.select_related("order").all()
        order_id = request.query_params.get("order_id")
        if order_id:
            try:
                queryset = queryset.filter(order_id=int(order_id))
            except ValueError:
                return Response(
                    {"error": "Tham số order_id phải là số nguyên."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        return Response(OrderItemSerializer(queryset, many=True).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Thêm sản phẩm vào đơn hàng (POST /order_items)",
        description=(
            "Thêm 1 hoặc nhiều sản phẩm vào đơn hàng đã tạo. "
            "Không tự động trừ kho để Client chủ động cập nhật tồn kho qua PUT /products/{id}."
        ),
        request=StandaloneOrderItemsCreateSerializer,
        responses={201: OrderItemSerializer(many=True)},
        examples=[
            OpenApiExample(
                "Thêm danh sách sản phẩm",
                value={
                    "order_id": 1,
                    "items": [
                        {"product_id": 1, "quantity": 2, "unit_price": 29990000},
                        {"product_id": 3, "quantity": 1, "unit_price": 6990000},
                    ],
                },
                request_only=True,
            ),
            OpenApiExample(
                "Thêm một sản phẩm",
                value={
                    "order_id": 1,
                    "product_id": 1,
                    "quantity": 2,
                    "unit_price": 29990000,
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request):
        # Hỗ trợ cả dạng raw JSON array: [{"order_id": 1, "product_id": 2, "quantity": 1, "unit_price": 100}]
        if isinstance(request.data, list):
            if not request.data:
                return Response(
                    {"error": "Danh sách order_items không được rỗng."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            entry_serializer = StandaloneOrderItemEntrySerializer(data=request.data, many=True)
            entry_serializer.is_valid(raise_exception=True)
            raw_entries = entry_serializer.validated_data
            for idx, entry in enumerate(raw_entries):
                if not entry.get("order_id"):
                    return Response(
                        {"error": f"Thiếu order_id cho phần tử thứ {idx + 1}."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
        else:
            serializer = StandaloneOrderItemsCreateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            validated = serializer.validated_data
            if validated.get("items") is not None:
                top_order_id = validated.get("order_id")
                raw_entries = []
                for entry in validated["items"]:
                    merged = dict(entry)
                    if not merged.get("order_id"):
                        merged["order_id"] = top_order_id
                    raw_entries.append(merged)
            else:
                raw_entries = [validated]

        client = ProductServiceClient()
        created_or_updated_items = []
        affected_orders = {}

        with transaction.atomic():
            for entry in raw_entries:
                order = get_object_or_404(Order, pk=entry["order_id"])
                if not order.can_modify_items():
                    return Response(
                        {
                            "error": (
                                f"Không thể thêm sản phẩm vào đơn hàng #{order.id} "
                                f"khi đang ở trạng thái {order.get_status_display()}."
                            )
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                product_id = entry["product_id"]
                quantity = entry["quantity"]
                product_name = entry.get("product_name", "").strip()
                unit_price = entry.get("unit_price")
                unit_cost = entry.get("unit_cost")

                # Lấy thông tin bổ sung (tên, giá vốn, giá bán mặc định) từ Product Service (read-only)
                if not product_name or unit_price is None or unit_cost is None:
                    try:
                        p_info = client.get_product(product_id)
                        if not product_name:
                            product_name = p_info.get("name", f"Product #{product_id}")
                        if unit_price is None:
                            unit_price = Decimal(str(p_info.get("price", "0.00")))
                        if unit_cost is None:
                            unit_cost = Decimal(str(p_info.get("cost_price", "0.00")))
                    except ProductServiceError:
                        if not product_name:
                            product_name = f"Product #{product_id}"
                        if unit_price is None:
                            unit_price = Decimal("0.00")
                        if unit_cost is None:
                            unit_cost = Decimal("0.00")

                existing_item = order.items.filter(product_id=product_id).first()
                if existing_item:
                    existing_item.quantity += quantity
                    existing_item.unit_price = unit_price
                    existing_item.unit_cost = unit_cost
                    if product_name:
                        existing_item.product_name = product_name
                    existing_item.save()
                    target_item = existing_item
                else:
                    target_item = OrderItem.objects.create(
                        order=order,
                        product_id=product_id,
                        product_name=product_name,
                        unit_price=unit_price,
                        unit_cost=unit_cost,
                        quantity=quantity,
                    )

                created_or_updated_items.append(target_item)
                affected_orders[order.id] = order

            for order in affected_orders.values():
                order.recalculate_total()

        serialized_items = OrderItemSerializer(created_or_updated_items, many=True).data
        primary_order = next(iter(affected_orders.values()))
        return Response(
            {
                "message": f"Đã thêm {len(serialized_items)} dòng sản phẩm vào đơn hàng thành công.",
                "order_id": primary_order.id,
                "order_code": primary_order.order_code,
                "order_total": str(primary_order.total_amount),
                "items": serialized_items,
            },
            status=status.HTTP_201_CREATED,
        )


class OrderStatusUpdateApiView(APIView):
    """
    API cập nhật trạng thái đơn hàng (PENDING, CONFIRMED, PROCESSING, SHIPPED, DELIVERED, COMPLETED, CANCELLED).
    Nếu chuyển sang trạng thái CANCELLED: tự động hoàn trả tồn kho cho Product Service.
    """

    @extend_schema(
        summary="Cập nhật trạng thái đơn hàng",
        request=OrderStatusUpdateSerializer,
        responses=OrderSerializer,
    )
    def patch(self, request, order_id):
        order = get_object_or_404(Order.objects.prefetch_related("items"), pk=order_id)
        serializer = OrderStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data["status"]
        old_status = order.status

        if old_status == new_status:
            return Response(
                {"message": f"Đơn hàng đã ở trạng thái {order.get_status_display()}."},
                status=status.HTTP_200_OK,
            )

        if old_status == OrderStatus.CANCELLED:
            return Response(
                {"error": "Không thể thay đổi trạng thái của đơn hàng đã hủy."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Xử lý hoàn kho khi hủy đơn hàng
        if new_status == OrderStatus.CANCELLED and old_status != OrderStatus.CANCELLED:
            client = ProductServiceClient()
            for item in order.items.all():
                try:
                    client.restore_stock(item.product_id, item.quantity)
                except ProductServiceError as e:
                    return Response(
                        {"error": f"Không thể hoàn tồn kho cho sản phẩm {item.product_name}: {e.message}"},
                        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    )

        order.status = new_status
        update_fields = ["status", "updated_at"]
        if new_status == OrderStatus.COMPLETED:
            order.payment_status = PaymentStatus.PAID
            order.shipping_status = ShippingStatus.DELIVERED
            update_fields.extend(["payment_status", "shipping_status"])
        order.save(update_fields=update_fields)

        return Response(
            {
                "message": f"Cập nhật trạng thái đơn hàng thành công từ {old_status} sang {new_status}.",
                "order": OrderSerializer(order).data,
            },
            status=status.HTTP_200_OK,
        )

    put = patch


class OrderItemListCreateApiView(APIView):
    """
    API quản lý danh sách sản phẩm trong đơn hàng (legacy nested endpoint):
    - GET: Xem toàn bộ sản phẩm trong đơn.
    - POST: Thêm (tạo) sản phẩm mới vào đơn hàng (tự kiểm tra và trừ tồn kho từ Product Service).
    """

    @extend_schema(summary="Xem sản phẩm trong đơn hàng", responses=OrderItemSerializer(many=True))
    def get(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        items = order.items.all()
        return Response(OrderItemSerializer(items, many=True).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Thêm sản phẩm vào đơn (tự động kiểm tra & trừ kho)",
        request=OrderItemCreateInputSerializer,
        responses={201: OrderItemSerializer},
    )
    def post(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        if not order.can_modify_items():
            return Response(
                {"error": f"Không thể thêm sản phẩm khi đơn hàng ở trạng thái {order.get_status_display()}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = OrderItemCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product_id = serializer.validated_data["product_id"]
        quantity = serializer.validated_data["quantity"]

        client = ProductServiceClient()
        try:
            stock_data = client.check_stock(product_id=product_id, quantity=quantity)
            client.reduce_stock(product_id=product_id, quantity=quantity)
        except ProductServiceError as e:
            return Response(
                {"error": f"Lỗi từ Dịch vụ Sản phẩm: {e.message}"},
                status=e.status_code,
            )

        existing_item = order.items.filter(product_id=product_id).first()
        if existing_item:
            existing_item.quantity += quantity
            existing_item.save()
            target_item = existing_item
        else:
            target_item = OrderItem.objects.create(
                order=order,
                product_id=product_id,
                product_name=stock_data["name"],
                unit_price=Decimal(str(stock_data["price"])),
                unit_cost=Decimal(str(stock_data.get("cost_price", "0.00"))),
                quantity=quantity,
            )

        order.recalculate_total()
        return Response(
            {
                "message": f"Đã thêm sản phẩm '{target_item.product_name}' vào đơn hàng thành công.",
                "item": OrderItemSerializer(target_item).data,
                "order_total": str(order.total_amount),
            },
            status=status.HTTP_201_CREATED,
        )


class OrderItemDetailApiView(APIView):
    """
    API quản lý sản phẩm cụ thể trong đơn hàng:
    - GET: Xem chi tiết sản phẩm trong đơn.
    - PUT/PATCH: Cập nhật số lượng sản phẩm (kiểm tra tồn kho tăng/giảm tương ứng).
    - DELETE: Xóa sản phẩm khỏi đơn hàng (hoàn trả tồn kho về Product Service).
    """

    @extend_schema(summary="Xem chi tiết 1 sản phẩm trong đơn", responses=OrderItemSerializer)
    def get(self, request, order_id, item_id):
        item = get_object_or_404(OrderItem, order_id=order_id, pk=item_id)
        return Response(OrderItemSerializer(item).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Cập nhật số lượng sản phẩm trong đơn",
        request=OrderItemUpdateInputSerializer,
        responses=OrderItemSerializer,
    )
    def put(self, request, order_id, item_id):
        order = get_object_or_404(Order, pk=order_id)
        if not order.can_modify_items():
            return Response(
                {"error": f"Không thể cập nhật sản phẩm khi đơn hàng ở trạng thái {order.get_status_display()}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        item = get_object_or_404(OrderItem, order=order, pk=item_id)
        serializer = OrderItemUpdateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_quantity = serializer.validated_data["quantity"]
        old_quantity = item.quantity

        if new_quantity == old_quantity:
            return Response(OrderItemSerializer(item).data, status=status.HTTP_200_OK)

        client = ProductServiceClient()
        delta = new_quantity - old_quantity

        try:
            if delta > 0:
                client.check_stock(product_id=item.product_id, quantity=delta)
                client.reduce_stock(product_id=item.product_id, quantity=delta)
            else:
                client.restore_stock(product_id=item.product_id, quantity=abs(delta))
        except ProductServiceError as e:
            return Response(
                {"error": f"Không thể cập nhật số lượng sản phẩm: {e.message}"},
                status=e.status_code,
            )

        item.quantity = new_quantity
        item.save()
        order.recalculate_total()

        return Response(
            {
                "message": f"Đã cập nhật số lượng sản phẩm '{item.product_name}' thành {new_quantity}.",
                "item": OrderItemSerializer(item).data,
                "order_total": str(order.total_amount),
            },
            status=status.HTTP_200_OK,
        )

    patch = put

    @extend_schema(summary="Xóa sản phẩm khỏi đơn hàng (tự động hoàn kho)", responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, order_id, item_id):
        order = get_object_or_404(Order, pk=order_id)
        if not order.can_modify_items():
            return Response(
                {"error": f"Không thể xóa sản phẩm khi đơn hàng ở trạng thái {order.get_status_display()}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        item = get_object_or_404(OrderItem, order=order, pk=item_id)
        product_name = item.product_name
        product_id = item.product_id
        quantity_to_restore = item.quantity

        client = ProductServiceClient()
        try:
            client.restore_stock(product_id=product_id, quantity=quantity_to_restore)
        except ProductServiceError as e:
            return Response(
                {"error": f"Lỗi khi hoàn tồn kho về Dịch vụ Sản phẩm: {e.message}"},
                status=e.status_code,
            )

        item.delete()
        order.recalculate_total()

        return Response(
            {
                "message": f"Đã xóa sản phẩm '{product_name}' khỏi đơn hàng và hoàn trả {quantity_to_restore} sản phẩm vào kho.",
                "order_total": str(order.total_amount),
            },
            status=status.HTTP_200_OK,
        )
