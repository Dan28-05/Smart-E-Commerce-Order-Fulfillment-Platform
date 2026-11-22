from django.contrib import admin
from reports.models import ReportSnapshot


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
