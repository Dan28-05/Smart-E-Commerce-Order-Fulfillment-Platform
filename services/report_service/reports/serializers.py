from decimal import Decimal
from rest_framework import serializers
from reports.models import OrderReport, ProductReport, ReportSnapshot, ReportType


class ReportSnapshotSerializer(serializers.ModelSerializer):
    report_type_display = serializers.CharField(source="get_report_type_display", read_only=True)

    class Meta:
        model = ReportSnapshot
        fields = [
            "id",
            "report_code",
            "report_type",
            "report_type_display",
            "filter_status",
            "total_stock_quantity",
            "total_sold_quantity",
            "total_revenue",
            "total_cost",
            "total_profit",
            "payload",
            "created_at",
        ]
        read_only_fields = fields


class GenerateSnapshotInputSerializer(serializers.Serializer):
    report_type = serializers.ChoiceField(choices=ReportType.choices, default=ReportType.SUMMARY)
    status = serializers.CharField(required=False, allow_blank=True, default="")


class ReportItemInputSerializer(serializers.Serializer):
    """
    Mỗi phần tử trong danh sách báo cáo theo đúng đặc tả đề bài:
    {product_id, total_sold, revenue, cost} (kèm product_name, sku tùy chọn).
    """
    product_id = serializers.IntegerField(required=True, min_value=1)
    total_sold = serializers.IntegerField(required=True, min_value=1)
    revenue = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.00"), required=True)
    cost = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.00"), required=True)
    product_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    sku = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")


class OrderReportSourceSerializer(serializers.Serializer):
    order_id = serializers.IntegerField(min_value=1)


class OrderReportCreateSerializer(serializers.Serializer):
    """
    Payload cho POST /reports/orders.
    Hỗ trợ gửi object kèm `items`, gửi 1 item đơn lẻ, hoặc gửi raw JSON list trực tiếp.
    """
    order_id = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    order_code = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    customer_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    customer_email = serializers.EmailField(required=False, allow_blank=True, default="")
    status = serializers.CharField(max_length=32, required=False, allow_blank=True, default="COMPLETED")
    items = ReportItemInputSerializer(many=True, required=False)

    # Fallback nếu người dùng gửi 1 phần tử phẳng {order_id?, product_id, total_sold, revenue, cost}
    product_id = serializers.IntegerField(required=False, min_value=1)
    total_sold = serializers.IntegerField(required=False, min_value=1)
    revenue = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.00"), required=False)
    cost = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.00"), required=False)
    product_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    sku = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        items = attrs.get("items")
        if items is not None:
            if len(items) == 0:
                raise serializers.ValidationError({"items": "Danh sách sản phẩm báo cáo không được rỗng."})
            return attrs

        missing = [f for f in ("product_id", "total_sold", "revenue", "cost") if attrs.get(f) is None]
        if missing:
            raise serializers.ValidationError(
                {"detail": f"Cần truyền danh sách `items` hoặc đầy đủ các trường: {', '.join(missing)}."}
            )
        return attrs


class ProductReportCreateSerializer(serializers.Serializer):
    """
    Payload cho POST /reports/products.
    Hỗ trợ gửi {"items": [...]}, gửi 1 sản phẩm đơn lẻ, hoặc gửi raw JSON list trực tiếp.
    """
    order_id = serializers.IntegerField(required=False, min_value=1)
    items = ReportItemInputSerializer(many=True, required=False)
    product_id = serializers.IntegerField(required=False, min_value=1)
    total_sold = serializers.IntegerField(required=False, min_value=1)
    revenue = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.00"), required=False)
    cost = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.00"), required=False)
    product_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    sku = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        items = attrs.get("items")
        if items is not None:
            if len(items) == 0:
                raise serializers.ValidationError({"items": "Danh sách sản phẩm báo cáo không được rỗng."})
            return attrs

        missing = [f for f in ("product_id", "total_sold", "revenue", "cost") if attrs.get(f) is None]
        if missing:
            raise serializers.ValidationError(
                {"detail": f"Cần truyền danh sách `items` hoặc đầy đủ các trường: {', '.join(missing)}."}
            )
        return attrs


class OrderReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderReport
        fields = [
            "id",
            "report_code",
            "order_id",
            "order_code",
            "customer_name",
            "customer_email",
            "order_status",
            "total_sold",
            "revenue",
            "cost",
            "profit",
            "profit_margin_percent",
            "items",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ProductReportSerializer(serializers.ModelSerializer):
    current_stock = serializers.IntegerField(read_only=True, required=False, allow_null=True)

    class Meta:
        model = ProductReport
        fields = [
            "id",
            "product_id",
            "product_name",
            "sku",
            "total_sold",
            "revenue",
            "cost",
            "profit",
            "profit_margin_percent",
            "orders_count",
            "current_stock",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
