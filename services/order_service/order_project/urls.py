from django.contrib import admin
from django.urls import include, path
from django.http import JsonResponse

def service_root(request):
    return JsonResponse({
        "service": "Order Management Service (Dịch vụ Quản lý Đơn hàng)",
        "port": 8002,
        "architecture": "SOA (Service-Oriented Architecture)",
        "database": "order_db.sqlite3 (Isolated Database per Service)",
        "connected_product_service": "http://127.0.0.1:8001/api/products",
        "status": "healthy",
        "endpoints": {
            "orders_list_create": "/api/orders/",
            "order_detail": "/api/orders/<id>/",
            "order_status_update": "/api/orders/<id>/status/ (PATCH)",
            "order_items_list_create": "/api/orders/<id>/items/",
            "order_item_detail_update_delete": "/api/orders/<id>/items/<item_id>/",
            "admin": "/admin/",
        }
    })

urlpatterns = [
    path("", service_root, name="service-root"),
    path("admin/", admin.site.urls),
    path("api/", include("orders.urls")),
]
