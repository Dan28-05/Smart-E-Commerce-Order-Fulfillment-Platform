from decimal import Decimal
from django.db import models
from django.core.validators import MinValueValidator

class Product(models.Model):
    """
    Thực thể Sản phẩm thuộc dịch vụ Quản lý sản phẩm (Product Service).
    Lưu trữ thông tin chi tiết, giá bán và số lượng tồn kho độc lập.
    """
    name = models.CharField(
        max_length=255,
        verbose_name="Tên sản phẩm",
        help_text="Tên định danh của sản phẩm"
    )
    sku = models.CharField(
        max_length=64,
        unique=True,
        db_index=True,
        verbose_name="Mã SKU",
        help_text="Mã đơn vị lưu kho duy nhất"
    )
    description = models.TextField(
        blank=True,
        default="",
        verbose_name="Mô tả sản phẩm"
    )
    price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Đơn giá (VNĐ)"
    )
    cost_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Giá vốn / Chi phí nhập (VNĐ)"
    )
    stock_quantity = models.PositiveIntegerField(
        default=0,
        verbose_name="Số lượng tồn kho"
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Đang kinh doanh"
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Ngày tạo"
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Cập nhật lần cuối"
    )

    class Meta:
        ordering = ["-id"]
        verbose_name = "Sản phẩm"
        verbose_name_plural = "Danh sách sản phẩm"

    def __str__(self):
        return f"[{self.sku}] {self.name} (Tồn kho: {self.stock_quantity})"

    def check_availability(self, quantity: int) -> bool:
        """Kiểm tra xem số lượng tồn kho có đáp ứng được yêu cầu hay không."""
        return self.is_active and self.stock_quantity >= quantity

    def reduce_stock(self, quantity: int) -> bool:
        """Trừ số lượng tồn kho khi đơn hàng được đặt."""
        if not self.check_availability(quantity):
            return False
        self.stock_quantity -= quantity
        self.save(update_fields=["stock_quantity", "updated_at"])
        return True

    def restore_stock(self, quantity: int) -> None:
        """Hoàn trả số lượng tồn kho khi đơn hàng hoặc sản phẩm bị hủy."""
        self.stock_quantity += quantity
        self.save(update_fields=["stock_quantity", "updated_at"])
