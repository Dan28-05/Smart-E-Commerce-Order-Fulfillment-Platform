from django.contrib import admin
from products.models import Product

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["id", "sku", "name", "price", "stock_quantity", "is_active", "updated_at"]
    list_filter = ["is_active", "created_at"]
    search_fields = ["name", "sku", "description"]
    list_editable = ["price", "stock_quantity", "is_active"]
