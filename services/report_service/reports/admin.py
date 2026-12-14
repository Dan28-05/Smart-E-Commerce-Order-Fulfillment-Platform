from django.contrib import admin
from reports.models import OrderReport, ProductReport, ReportSnapshot


@admin.register(OrderReport)
class OrderReportAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "report_code",
        "order_id",
        "order_code",
        "customer_name",
        "total_sold",
        "revenue",
        "cost",
        "profit",
        "profit_margin_percent",
        "created_at",
    ]
    search_fields = ["report_code", "order_code", "customer_name", "customer_email"]
    readonly_fields = ["report_code", "created_at", "updated_at"]


@admin.register(ProductReport)
class ProductReportAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "product_id",
        "sku",
        "product_name",
        "total_sold",
        "revenue",
        "cost",
        "profit",
        "profit_margin_percent",
        "orders_count",
        "updated_at",
    ]
    search_fields = ["product_name", "sku"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(ReportSnapshot)
class ReportSnapshotAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "report_code",
        "report_type",
        "total_stock_quantity",
        "total_sold_quantity",
        "total_revenue",
        "total_cost",
        "total_profit",
        "created_at",
    ]
    list_filter = ["report_type", "created_at"]
    search_fields = ["report_code", "filter_status"]
    readonly_fields = ["report_code", "created_at"]
