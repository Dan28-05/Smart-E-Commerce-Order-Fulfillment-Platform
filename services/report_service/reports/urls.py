from django.urls import path
from reports.views import (
    OrderReportApiView,
    ProductReportApiView,
    ReportSnapshotDetailApiView,
    ReportSnapshotGenerateApiView,
    ReportSnapshotListApiView,
    SummaryReportApiView,
    WorkflowOrderReportDetailView,
    WorkflowOrderReportListCreateView,
    WorkflowProductReportDetailView,
    WorkflowProductReportListCreateView,
)

urlpatterns = [
    # Báo cáo trực tiếp (Tổng hợp, Theo sản phẩm, Theo đơn hàng) - Legacy /api/ prefix
    path("reports/summary/", SummaryReportApiView.as_view(), name="report-summary"),
    path("reports/products/", ProductReportApiView.as_view(), name="report-products"),
    path("reports/orders/", OrderReportApiView.as_view(), name="report-orders"),

    # Quản lý lịch sử bản lưu báo cáo trong report_db.sqlite3
    path("reports/snapshots/", ReportSnapshotListApiView.as_view(), name="report-snapshot-list"),
    path("reports/snapshots/generate/", ReportSnapshotGenerateApiView.as_view(), name="report-snapshot-generate"),
    path("reports/snapshots/<int:snapshot_id>/", ReportSnapshotDetailApiView.as_view(), name="report-snapshot-detail"),
]

workflow_urlpatterns = [
    # Route chuẩn theo đề bài (không cần /api, chấp nhận cả có và không có dấu / cuối)
    path("reports/orders", WorkflowOrderReportListCreateView.as_view(), name="wf-report-orders"),
    path("reports/orders/", WorkflowOrderReportListCreateView.as_view(), name="wf-report-orders-slash"),
    path("reports/orders/<int:report_id>", WorkflowOrderReportDetailView.as_view(), name="wf-report-order-detail"),
    path("reports/orders/<int:report_id>/", WorkflowOrderReportDetailView.as_view(), name="wf-report-order-detail-slash"),
    path("reports/products", WorkflowProductReportListCreateView.as_view(), name="wf-report-products"),
    path("reports/products/", WorkflowProductReportListCreateView.as_view(), name="wf-report-products-slash"),
    path("reports/products/<int:report_id>", WorkflowProductReportDetailView.as_view(), name="wf-report-product-detail"),
    path("reports/products/<int:report_id>/", WorkflowProductReportDetailView.as_view(), name="wf-report-product-detail-slash"),
    path("reports/summary", SummaryReportApiView.as_view(), name="wf-report-summary"),
    path("reports/summary/", SummaryReportApiView.as_view(), name="wf-report-summary-slash"),
]
