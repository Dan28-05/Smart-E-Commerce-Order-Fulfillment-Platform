"""
Script khởi tạo dữ liệu mẫu cho Dịch vụ Sản phẩm (Product Service).
Chạy: python services/seed_data.py
"""
import os
import sys
from pathlib import Path

# Thêm thư mục product_service vào sys.path
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR / "product_service"))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "product_project.settings")

import django
django.setup()

from products.models import Product

SAMPLE_PRODUCTS = [
    {
        "sku": "IP15PM-256",
        "name": "iPhone 15 Pro Max 256GB Titan Tự Nhiên",
        "description": "Chip A17 Pro mạnh mẽ, camera tiềm vọng 5x, khung titan sang trọng.",
        "price": 29990000.00,
        "cost_price": 24500000.00,
        "stock_quantity": 10,
        "is_active": True,
    },
    {
        "sku": "DELL-XPS15",
        "name": "Laptop Dell XPS 15 9530 Core i7 / 32GB / 1TB / RTX 4060",
        "description": "Màn hình OLED 3.5K sắc nét, vỏ nhôm nguyên khối cao cấp.",
        "price": 45000000.00,
        "cost_price": 37000000.00,
        "stock_quantity": 5,
        "is_active": True,
    },
    {
        "sku": "SONY-XM5",
        "name": "Tai nghe chống ồn Sony WH-1000XM5",
        "description": "Công nghệ chống ồn hàng đầu thế giới, âm thanh Hi-Res chất lượng cao.",
        "price": 6990000.00,
        "cost_price": 5200000.00,
        "stock_quantity": 20,
        "is_active": True,
    },
    {
        "sku": "LOGI-MXMECH",
        "name": "Bàn phím cơ không dây Logitech MX Mechanical",
        "description": "Switch Tactile Quiet, đèn nền thông minh, kết nối đa thiết bị.",
        "price": 3490000.00,
        "cost_price": 2400000.00,
        "stock_quantity": 15,
        "is_active": True,
    },
    {
        "sku": "LG-27UL850",
        "name": "Màn hình đồ họa LG 27 inch 4K IPS HDR",
        "description": "Độ phân giải 4K, 99% sRGB, hỗ trợ sạc Type-C 60W.",
        "price": 8500000.00,
        "cost_price": 6500000.00,
        "stock_quantity": 8,
        "is_active": True,
    },
]

def seed():
    print("🌱 Đang khởi tạo dữ liệu mẫu cho Product Service (product_db.sqlite3)...")
    created_count = 0
    updated_count = 0
    for p_data in SAMPLE_PRODUCTS:
        product, created = Product.objects.update_or_create(
            sku=p_data["sku"],
            defaults=p_data,
        )
        if created:
            created_count += 1
            print(f"  + Tạo mới: [{product.sku}] {product.name} (Tồn kho: {product.stock_quantity}, Giá: {product.price:,.0f} đ)")
        else:
            updated_count += 1
            print(f"  ~ Cập nhật: [{product.sku}] {product.name} (Tồn kho: {product.stock_quantity}, Giá: {product.price:,.0f} đ)")

    print(f"\n✅ Hoàn tất! Tạo mới: {created_count}, Cập nhật: {updated_count} sản phẩm.")

if __name__ == "__main__":
    seed()
