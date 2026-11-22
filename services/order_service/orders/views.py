from decimal import Decimal
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from orders.client import ProductServiceClient, ProductServiceError
from orders.models import Order, OrderItem, OrderStatus
from orders.serializers import (
    OrderCreateSerializer,
    OrderItemCreateInputSerializer,
    OrderItemSerializer,
    OrderItemUpdateInputSerializer,
    OrderSerializer,
    OrderStatusUpdateSerializer,
    OrderUpdateSerializer,
)


class OrderListCreateApiView(APIView):
    """
    API xem danh sách đơn hàng và tạo đơn hàng mới (Order Service - Port 8002).
    Khi tạo đơn, tự động gọi Product Service (Port 8001) để kiểm tra tồn kho và trừ kho.
    """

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

    def post(self, request):
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        items_input = data.get("items", [])
        client = ProductServiceClient()

        # Bước 1: Kiểm tra tồn kho tất cả sản phẩm qua Product Service trước
        verified_products = []
        try:
            for item in items_input:
                p_id = item["product_id"]
                p_qty = item["quantity"]
                # Gọi Product Service API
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

        # Bước 2: Tạo đơn hàng và trừ kho
        reduced_items = []
        try:
            with transaction.atomic():
                order = Order.objects.create(
                    customer_name=data["customer_name"],
                    customer_email=data["customer_email"],
                    customer_phone=data["customer_phone"],
                    shipping_address=data["shipping_address"],
                    notes=data.get("notes", ""),
                    status=OrderStatus.PENDING,
                )

                for p in verified_products:
                    # Trừ kho trên Product Service
                    client.reduce_stock(p["product_id"], p["quantity"])
                    reduced_items.append((p["product_id"], p["quantity"]))

                    # Tạo OrderItem trong database riêng của Order Service
                    OrderItem.objects.create(
                        order=order,
                        product_id=p["product_id"],
                        product_name=p["name"],
                        unit_price=p["price"],
                        unit_cost=p["cost_price"],
                        quantity=p["quantity"],
                    )

                order.recalculate_total()

        except Exception as e:
            # Cơ chế bù trừ (Compensation Transaction) theo nguyên tắc Saga/SOA nếu xảy ra lỗi
            for p_id, qty in reduced_items:
                try:
                    client.restore_stock(p_id, qty)
                except Exception:
                    pass
            return Response(
                {"error": f"Lỗi trong quá trình tạo đơn hàng: {str(e)}"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderDetailApiView(APIView):
    """
    API xem chi tiết, cập nhật và xóa đơn hàng.
    """

    def get(self, request, order_id):
        order = get_object_or_404(Order.objects.prefetch_related("items"), pk=order_id)
        return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)

    def put(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        serializer = OrderUpdateSerializer(order, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(OrderSerializer(order).data, status=status.HTTP_200_OK)

    patch = put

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


class OrderStatusUpdateApiView(APIView):
    """
    API cập nhật trạng thái đơn hàng (PENDING, CONFIRMED, PROCESSING, SHIPPED, DELIVERED, CANCELLED).
    Nếu chuyển sang trạng thái CANCELLED: tự động hoàn trả tồn kho cho Product Service.
    """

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
        order.save(update_fields=["status", "updated_at"])

        return Response(
            {
                "message": f"Cập nhật trạng thái đơn hàng thành công từ {old_status} sang {new_status}.",
                "order": OrderSerializer(order).data,
            },
            status=status.HTTP_200_OK,
        )


class OrderItemListCreateApiView(APIView):
    """
    API quản lý danh sách sản phẩm trong đơn hàng:
    - GET: Xem toàn bộ sản phẩm trong đơn.
    - POST: Thêm (tạo) sản phẩm mới vào đơn hàng (kiểm tra và trừ tồn kho từ Product Service).
    """

    def get(self, request, order_id):
        order = get_object_or_404(Order, pk=order_id)
        items = order.items.all()
        return Response(OrderItemSerializer(items, many=True).data, status=status.HTTP_200_OK)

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
            # 1. Kiểm tra tồn kho trên Product Service
            stock_data = client.check_stock(product_id=product_id, quantity=quantity)
            # 2. Trừ tồn kho trên Product Service
            client.reduce_stock(product_id=product_id, quantity=quantity)
        except ProductServiceError as e:
            return Response(
                {"error": f"Lỗi từ Dịch vụ Sản phẩm: {e.message}"},
                status=e.status_code,
            )

        # 3. Thêm hoặc cộng dồn vào OrderItem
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

    def get(self, request, order_id, item_id):
        item = get_object_or_404(OrderItem, order_id=order_id, pk=item_id)
        return Response(OrderItemSerializer(item).data, status=status.HTTP_200_OK)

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
                # Tăng số lượng mua: kiểm tra và trừ thêm tồn kho
                client.check_stock(product_id=item.product_id, quantity=delta)
                client.reduce_stock(product_id=item.product_id, quantity=delta)
            else:
                # Giảm số lượng mua: hoàn trả tồn kho phần dư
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
            # Hoàn trả tồn kho về Product Service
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
