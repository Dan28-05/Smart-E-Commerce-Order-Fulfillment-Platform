from django.contrib import admin
from orders.models import Order, OrderItem

class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ["product_id", "product_name", "unit_price", "subtotal", "created_at"]

@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["id", "order_code", "customer_name", "customer_phone", "status", "total_amount", "created_at"]
    list_filter = ["status", "created_at"]
    search_fields = ["order_code", "customer_name", "customer_phone", "customer_email"]
    inlines = [OrderItemInline]

@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ["id", "order", "product_id", "product_name", "unit_price", "quantity", "subtotal"]
    search_fields = ["product_name", "order__order_code"]
