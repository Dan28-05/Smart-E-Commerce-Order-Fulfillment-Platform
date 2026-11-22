from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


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
        "endpoints": {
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
    path("api/", include("reports.urls")),
]
