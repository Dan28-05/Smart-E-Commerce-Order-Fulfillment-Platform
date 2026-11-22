from rest_framework import serializers
from orders.models import Order, OrderItem, OrderStatus


class OrderItemSerializer(serializers.ModelSerializer):
    """Serializer hiển thị thông tin sản phẩm trong đơn hàng."""
    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product_id",
            "product_name",
            "unit_price",
            "unit_cost",
            "quantity",
            "subtotal",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "product_name", "unit_price", "unit_cost", "subtotal", "created_at", "updated_at"]


class OrderItemCreateInputSerializer(serializers.Serializer):
    """Payload thêm sản phẩm vào đơn hàng."""
    product_id = serializers.IntegerField(required=True, min_value=1)
    quantity = serializers.IntegerField(required=False, default=1, min_value=1)


class OrderItemUpdateInputSerializer(serializers.Serializer):
    """Payload cập nhật số lượng sản phẩm trong đơn hàng."""
    quantity = serializers.IntegerField(required=True, min_value=1)


class OrderSerializer(serializers.ModelSerializer):
    """Serializer hiển thị thông tin đầy đủ của đơn hàng kèm các mặt hàng."""
    items = OrderItemSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "order_code",
            "customer_name",
            "customer_email",
            "customer_phone",
            "shipping_address",
            "status",
            "status_display",
            "total_amount",
            "notes",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "order_code", "total_amount", "created_at", "updated_at"]


class OrderCreateSerializer(serializers.Serializer):
    """Payload tạo đơn hàng mới (kèm danh sách sản phẩm tùy chọn)."""
    customer_name = serializers.CharField(max_length=255, required=True)
    customer_email = serializers.EmailField(required=True)
    customer_phone = serializers.CharField(max_length=32, required=True)
    shipping_address = serializers.CharField(required=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = OrderItemCreateInputSerializer(many=True, required=False, default=list)


class OrderUpdateSerializer(serializers.ModelSerializer):
    """Payload cập nhật thông tin chung của đơn hàng."""
    class Meta:
        model = Order
        fields = [
            "customer_name",
            "customer_email",
            "customer_phone",
            "shipping_address",
            "notes",
        ]


class OrderStatusUpdateSerializer(serializers.Serializer):
    """Payload cập nhật trạng thái đơn hàng."""
    status = serializers.ChoiceField(choices=OrderStatus.choices, required=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
