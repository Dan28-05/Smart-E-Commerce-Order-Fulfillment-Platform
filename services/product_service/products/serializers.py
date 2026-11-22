from rest_framework import serializers
from products.models import Product

class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "sku",
            "description",
            "price",
            "cost_price",
            "stock_quantity",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_stock_quantity(self, value):
        if value < 0:
            raise serializers.ValidationError("Số lượng tồn kho không được âm.")
        return value

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Đơn giá không được nhỏ hơn 0.")
        return value


class QuantityOperationSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, required=True)


class StockCheckResponseSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    name = serializers.CharField()
    sku = serializers.CharField()
    price = serializers.DecimalField(max_digits=12, decimal_places=2)
    cost_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    requested_quantity = serializers.IntegerField()
    current_stock = serializers.IntegerField()
    is_available = serializers.BooleanField()
    message = serializers.CharField()
