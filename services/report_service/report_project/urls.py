from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from reports.urls import workflow_urlpatterns


def filter_duplicate_schema_endpoints(endpoints):
    """Giữ schema Swagger gọn gàng: loại bỏ bản trùng có trailing slash ở route gốc."""
    seen = set()
    filtered = []
    for path_str, path_regex, method, callback in endpoints:
        if not path_str.startswith("/api/") and path_str != "/" and path_str.endswith("/"):
            continue
        key = (path_str, method)
        if key in seen:
            continue
        seen.add(key)
        filtered.append((path_str, path_regex, method, callback))
    return filtered


def service_root(request):
    return JsonResponse({
        "service": "Report & Analytics Service (Dịch vụ Báo cáo Thống kê)",
        "port": 8003,
        "architecture": "SOA (Service-Oriented Architecture)",
        "database": "report_db.sqlite3 (Isolated Database per Service)",
        "connected_services": {
            "product_service": "http://127.0.0.1:8001/api/products",
            "order_service": "http://127.0.0.1:8002/api/orders",
        },
        "status": "healthy",
        "swagger_ui": "/swagger/",
        "openapi_schema": "/api/schema/",
        "workflow_endpoints": {
            "order_reports_list_create": "/reports/orders (GET, POST)",
            "order_report_detail": "/reports/orders/<id> (GET, DELETE)",
            "product_reports_list_create": "/reports/products (GET, POST)",
            "product_report_detail": "/reports/products/<id> (GET, DELETE)",
        },
        "legacy_api_endpoints": {
            "summary_report": "/api/reports/summary/",
            "product_report": "/api/reports/products/",
            "order_report": "/api/reports/orders/",
            "snapshots_list": "/api/reports/snapshots/",
            "snapshots_generate": "/api/reports/snapshots/generate/ (POST)",
            "snapshot_detail_delete": "/api/reports/snapshots/<id>/",
            "admin": "/admin/",
        },
    })


urlpatterns = [
    path("", service_root, name="service-root"),
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("swagger/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    path("api/", include("reports.urls")),
    path("", include(workflow_urlpatterns)),
]
