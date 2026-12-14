from django.urls import path
from orders.views import (
    OrderDetailApiView,
    OrderItemDetailApiView,
    OrderItemListCreateApiView,
    OrderListCreateApiView,
    OrderStatusUpdateApiView,
    StandaloneOrderItemApiView,
)

urlpatterns = [
    # Quản lý đơn hàng (Orders) - Legacy /api/ prefix
    path("orders/", OrderListCreateApiView.as_view(), name="order-list-create"),
    path("orders/<int:order_id>/", OrderDetailApiView.as_view(), name="order-detail"),
    path("orders/<int:order_id>/status/", OrderStatusUpdateApiView.as_view(), name="order-status-update"),
    path("order_items/", StandaloneOrderItemApiView.as_view(), name="api-order-items"),

    # Quản lý sản phẩm trong đơn hàng (Order Items: tạo, xem, cập nhật, xóa)
    path("orders/<int:order_id>/items/", OrderItemListCreateApiView.as_view(), name="order-item-list-create"),
    path("orders/<int:order_id>/items/<int:item_id>/", OrderItemDetailApiView.as_view(), name="order-item-detail"),
]

workflow_urlpatterns = [
    # Route chuẩn theo đề bài (không cần /api, chấp nhận cả có và không có dấu / cuối)
    path("orders", OrderListCreateApiView.as_view(), name="wf-order-list-create"),
    path("orders/", OrderListCreateApiView.as_view(), name="wf-order-list-create-slash"),
    path("orders/<int:order_id>", OrderDetailApiView.as_view(), name="wf-order-detail"),
    path("orders/<int:order_id>/", OrderDetailApiView.as_view(), name="wf-order-detail-slash"),
    path("orders/<int:order_id>/status", OrderStatusUpdateApiView.as_view(), name="wf-order-status"),
    path("orders/<int:order_id>/status/", OrderStatusUpdateApiView.as_view(), name="wf-order-status-slash"),
    path("order_items", StandaloneOrderItemApiView.as_view(), name="wf-order-items"),
    path("order_items/", StandaloneOrderItemApiView.as_view(), name="wf-order-items-slash"),
]
