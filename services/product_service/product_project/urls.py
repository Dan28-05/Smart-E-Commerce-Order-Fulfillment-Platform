from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

from products.urls import workflow_urlpatterns


def filter_duplicate_schema_endpoints(endpoints):
    """Giữ schema Swagger gọn gàng: loại bỏ bản trùng có trailing slash ở route gốc."""
    seen = set()
    filtered = []
    for path_str, path_regex, method, callback in endpoints:
        # Bỏ các route trùng lặp dạng /products/ (giữ /products và /api/products/)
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
        "service": "Product Management Service (Dịch vụ Quản lý Sản phẩm)",
        "port": 8001,
        "architecture": "SOA (Service-Oriented Architecture)",
        "database": "product_db.sqlite3 (Isolated Database per Service)",
        "status": "healthy",
        "swagger_ui": "/swagger/",
        "openapi_schema": "/api/schema/",
        "workflow_endpoints": {
            "products_list_create": "/products",
            "product_detail_update": "/products/<id>",
        },
        "legacy_api_endpoints": {
            "products_list_create": "/api/products/",
            "product_detail": "/api/products/<id>/",
            "check_stock": "/api/products/<id>/check-stock/?quantity=X",
            "reduce_stock": "/api/products/<id>/reduce-stock/ (POST)",
            "restore_stock": "/api/products/<id>/restore-stock/ (POST)",
            "admin": "/admin/",
        },
    })


urlpatterns = [
    path("", service_root, name="service-root"),
    path("admin/", admin.site.urls),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("swagger/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    path("api/", include("products.urls")),
    path("", include(workflow_urlpatterns)),
]
