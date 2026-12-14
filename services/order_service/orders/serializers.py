from decimal import Decimal
from rest_framework import serializers
from orders.models import Order, OrderItem, OrderStatus, PaymentStatus, ShippingStatus


class CaseInsensitiveChoiceField(serializers.ChoiceField):
    """ChoiceField không phân biệt hoa thường (vd: 'completed' -> 'COMPLETED')."""

    def to_internal_value(self, data):
        if isinstance(data, str):
            data = data.strip().upper()
        return super().to_internal_value(data)


class OrderItemSerializer(serializers.ModelSerializer):
    """Serializer hiển thị thông tin sản phẩm trong đơn hàng."""

    order_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "order_id",
            "product_id",
            "product_name",
            "unit_price",
            "unit_cost",
            "quantity",
            "subtotal",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "order_id",
            "product_name",
            "unit_price",
            "unit_cost",
            "subtotal",
            "created_at",
            "updated_at",
        ]


class OrderItemCreateInputSerializer(serializers.Serializer):
    """Payload thêm sản phẩm vào đơn hàng (legacy endpoint /api/orders/<id>/items/)."""
    product_id = serializers.IntegerField(required=True, min_value=1)
    quantity = serializers.IntegerField(required=False, default=1, min_value=1)


class StandaloneOrderItemEntrySerializer(serializers.Serializer):
    """Một dòng sản phẩm cho endpoint POST /order_items."""
    order_id = serializers.IntegerField(required=False, min_value=1)
    product_id = serializers.IntegerField(required=True, min_value=1)
    quantity = serializers.IntegerField(required=True, min_value=1)
    unit_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
    )
    product_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    unit_cost = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
    )


class StandaloneOrderItemsCreateSerializer(serializers.Serializer):
    """
    Payload cho POST /order_items.
    Hỗ trợ 2 định dạng:
    1) Một sản phẩm: {"order_id": 1, "product_id": 2, "quantity": 2, "unit_price": 6990000}
    2) Danh sách sản phẩm: {"order_id": 1, "items": [{"product_id": 2, "quantity": 2, "unit_price": 6990000}]}
    """
    order_id = serializers.IntegerField(required=False, min_value=1)
    product_id = serializers.IntegerField(required=False, min_value=1)
    quantity = serializers.IntegerField(required=False, min_value=1)
    unit_price = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
    )
    product_name = serializers.CharField(max_length=255, required=False, allow_blank=True)
    unit_cost = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.00"),
        required=False,
    )
    items = StandaloneOrderItemEntrySerializer(many=True, required=False)

    def validate(self, attrs):
        items = attrs.get("items")
        if items is not None:
            if len(items) == 0:
                raise serializers.ValidationError({"items": "Danh sách sản phẩm không được rỗng."})
            top_order_id = attrs.get("order_id")
            for idx, entry in enumerate(items):
                if not entry.get("order_id") and not top_order_id:
                    raise serializers.ValidationError(
                        {"order_id": f"Thiếu order_id cho phần tử thứ {idx + 1}."}
                    )
            return attrs

        # Dạng single item
        if not attrs.get("order_id"):
            raise serializers.ValidationError({"order_id": "Vui lòng cung cấp order_id."})
        if not attrs.get("product_id"):
            raise serializers.ValidationError({"product_id": "Vui lòng cung cấp product_id."})
        if not attrs.get("quantity"):
            raise serializers.ValidationError({"quantity": "Vui lòng cung cấp quantity (>= 1)."})
        return attrs


class OrderItemUpdateInputSerializer(serializers.Serializer):
    """Payload cập nhật số lượng sản phẩm trong đơn hàng."""
    quantity = serializers.IntegerField(required=True, min_value=1)


class OrderSerializer(serializers.ModelSerializer):
    """Serializer hiển thị thông tin đầy đủ của đơn hàng kèm các mặt hàng."""
    items = OrderItemSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    payment_status_display = serializers.CharField(source="get_payment_status_display", read_only=True)
    shipping_status_display = serializers.CharField(source="get_shipping_status_display", read_only=True)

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
            "payment_status",
            "payment_status_display",
            "shipping_status",
            "shipping_status_display",
            "total_amount",
            "notes",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "order_code", "total_amount", "created_at", "updated_at"]


class OrderCreateSerializer(serializers.Serializer):
    """Payload tạo đơn hàng mới (chỉ bắt buộc customer_name và customer_email; items tùy chọn)."""
    customer_name = serializers.CharField(max_length=255, required=True)
    customer_email = serializers.EmailField(required=True)
    customer_phone = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    shipping_address = serializers.CharField(required=False, allow_blank=True, default="")
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = OrderItemCreateInputSerializer(many=True, required=False, default=list)


class OrderUpdateSerializer(serializers.ModelSerializer):
    """Payload cập nhật đơn hàng (hỗ trợ cập nhật status='completed', thanh toán, vận chuyển & thông tin khách)."""
    status = CaseInsensitiveChoiceField(choices=OrderStatus.choices, required=False)
    payment_status = CaseInsensitiveChoiceField(choices=PaymentStatus.choices, required=False)
    shipping_status = CaseInsensitiveChoiceField(choices=ShippingStatus.choices, required=False)

    class Meta:
        model = Order
        fields = [
            "customer_name",
            "customer_email",
            "customer_phone",
            "shipping_address",
            "status",
            "payment_status",
            "shipping_status",
            "notes",
        ]


class OrderStatusUpdateSerializer(serializers.Serializer):
    """Payload cập nhật trạng thái đơn hàng."""
    status = CaseInsensitiveChoiceField(choices=OrderStatus.choices, required=True)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
