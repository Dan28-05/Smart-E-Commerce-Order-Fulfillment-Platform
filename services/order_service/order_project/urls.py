from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from orders.urls import workflow_urlpatterns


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
        "service": "Order Management Service (Dịch vụ Quản lý Đơn hàng)",
        "port": 8002,
        "architecture": "SOA (Service-Oriented Architecture)",
        "database": "order_db.sqlite3 (Isolated Database per Service)",
        "connected_product_service": "http://127.0.0.1:8001/api/products",
        "status": "healthy",
        "swagger_ui": "/swagger/",
        "openapi_schema": "/api/schema/",
        "workflow_endpoints": {
            "orders_list_create": "/orders",
            "order_detail_update": "/orders/<id>",
            "order_items_list_create": "/order_items",
        },
        "legacy_api_endpoints": {
            "orders_list_create": "/api/orders/",
            "order_detail": "/api/orders/<id>/",
            "order_status_update": "/api/orders/<id>/status/ (PATCH)",
            "order_items_list_create": "/api/orders/<id>/items/",
            "order_item_detail_update_delete": "/api/orders/<id>/items/<item_id>/",
            "admin": "/admin/",
        },
    })


urlpatterns = [
    path("", service_root, name="service-root"),
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("swagger/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    path("api/", include("orders.urls")),
    path("", include(workflow_urlpatterns)),
]
