from django.urls import path
from orders.views import (
    OrderDetailApiView,
    OrderItemDetailApiView,
    OrderItemListCreateApiView,
    OrderListCreateApiView,
    OrderStatusUpdateApiView,
)

urlpatterns = [
    # Quản lý đơn hàng (Orders)
    path("orders/", OrderListCreateApiView.as_view(), name="order-list-create"),
    path("orders/<int:order_id>/", OrderDetailApiView.as_view(), name="order-detail"),
    path("orders/<int:order_id>/status/", OrderStatusUpdateApiView.as_view(), name="order-status-update"),

    # Quản lý sản phẩm trong đơn hàng (Order Items: tạo, xem, cập nhật, xóa)
    path("orders/<int:order_id>/items/", OrderItemListCreateApiView.as_view(), name="order-item-list-create"),
    path("orders/<int:order_id>/items/<int:item_id>/", OrderItemDetailApiView.as_view(), name="order-item-detail"),
]
