from django.urls import path
from reports.views import (
    OrderReportApiView,
    ProductReportApiView,
    ReportSnapshotDetailApiView,
    ReportSnapshotGenerateApiView,
    ReportSnapshotListApiView,
    SummaryReportApiView,
)

urlpatterns = [
    # Báo cáo trực tiếp (Tổng hợp, Theo sản phẩm, Theo đơn hàng)
    path("reports/summary/", SummaryReportApiView.as_view(), name="report-summary"),
    path("reports/products/", ProductReportApiView.as_view(), name="report-products"),
    path("reports/orders/", OrderReportApiView.as_view(), name="report-orders"),

    # Quản lý lịch sử bản lưu báo cáo trong report_db.sqlite3
    path("reports/snapshots/", ReportSnapshotListApiView.as_view(), name="report-snapshot-list"),
    path("reports/snapshots/generate/", ReportSnapshotGenerateApiView.as_view(), name="report-snapshot-generate"),
    path("reports/snapshots/<int:snapshot_id>/", ReportSnapshotDetailApiView.as_view(), name="report-snapshot-detail"),
]
