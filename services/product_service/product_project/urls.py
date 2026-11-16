from django.contrib import admin
from django.urls import include, path
from django.http import JsonResponse

def service_root(request):
    return JsonResponse({
        "service": "Product Management Service (Dịch vụ Quản lý Sản phẩm)",
        "port": 8001,
        "architecture": "SOA (Service-Oriented Architecture)",
        "database": "product_db.sqlite3 (Isolated Database per Service)",
        "status": "healthy",
        "endpoints": {
            "products_list_create": "/api/products/",
            "product_detail": "/api/products/<id>/",
            "check_stock": "/api/products/<id>/check-stock/?quantity=X",
            "reduce_stock": "/api/products/<id>/reduce-stock/ (POST)",
            "restore_stock": "/api/products/<id>/restore-stock/ (POST)",
            "admin": "/admin/",
        }
    })

urlpatterns = [
    path("", service_root, name="service-root"),
    path("admin/", admin.site.urls),
    path("api/", include("products.urls")),
]
