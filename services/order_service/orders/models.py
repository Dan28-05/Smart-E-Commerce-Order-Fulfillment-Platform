from decimal import Decimal
import uuid
from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator

class OrderStatus(models.TextChoices):
    PENDING = "PENDING", "Chờ xử lý"
    CONFIRMED = "CONFIRMED", "Đã xác nhận"
    PROCESSING = "PROCESSING", "Đang xử lý"
    SHIPPED = "SHIPPED", "Đang giao hàng"
    DELIVERED = "DELIVERED", "Đã giao hàng"
    COMPLETED = "COMPLETED", "Hoàn thành"
    CANCELLED = "CANCELLED", "Đã hủy"


class PaymentStatus(models.TextChoices):
    UNPAID = "UNPAID", "Chưa thanh toán"
    PAID = "PAID", "Đã thanh toán"


class ShippingStatus(models.TextChoices):
    PENDING = "PENDING", "Chờ vận chuyển"
    SHIPPING = "SHIPPING", "Đang vận chuyển"
    DELIVERED = "DELIVERED", "Đã giao thành công"


def generate_unique_order_code() -> str:
    """Sinh mã đơn hàng duy nhất, ví dụ ORD-20261116-A1B2C3"""
    date_part = timezone.now().strftime("%Y%m%d")
    random_part = uuid.uuid4().hex[:6].upper()
    return f"ORD-{date_part}-{random_part}"


class Order(models.Model):
    """
    Thực thể Đơn hàng trong Dịch vụ Quản lý Đơn hàng (Order Service).
    Lưu trữ thông tin khách hàng, địa chỉ giao nhận, trạng thái và tổng tiền.
    """
    order_code = models.CharField(
        max_length=64,
        unique=True,
        default=generate_unique_order_code,
        editable=False,
        db_index=True,
        verbose_name="Mã đơn hàng",
    )
    customer_name = models.CharField(
        max_length=255,
        verbose_name="Tên khách hàng",
    )
    customer_email = models.EmailField(
        verbose_name="Email khách hàng",
    )
    customer_phone = models.CharField(
        max_length=32,
        blank=True,
        default="",
        verbose_name="Số điện thoại",
    )
    shipping_address = models.TextField(
        blank=True,
        default="",
        verbose_name="Địa chỉ nhận hàng",
    )
    status = models.CharField(
        max_length=32,
        choices=OrderStatus.choices,
        default=OrderStatus.PENDING,
        db_index=True,
        verbose_name="Trạng thái đơn hàng",
    )
    payment_status = models.CharField(
        max_length=32,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
        verbose_name="Trạng thái thanh toán",
    )
    shipping_status = models.CharField(
        max_length=32,
        choices=ShippingStatus.choices,
        default=ShippingStatus.PENDING,
        verbose_name="Trạng thái vận chuyển",
    )
    total_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0.00,
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Tổng tiền đơn hàng (VNĐ)",
    )
    notes = models.TextField(
        blank=True,
        default="",
        verbose_name="Ghi chú đơn hàng",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name="Ngày tạo đơn",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Cập nhật lần cuối",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Đơn hàng"
        verbose_name_plural = "Danh sách đơn hàng"

    def __str__(self):
        return f"{self.order_code} - {self.customer_name} ({self.get_status_display()})"

    def recalculate_total(self):
        """Tính lại tổng tiền đơn hàng dựa trên các mặt hàng hiện có."""
        total = sum(item.subtotal for item in self.items.all())
        self.total_amount = total
        self.save(update_fields=["total_amount", "updated_at"])
        return total

    def can_modify_items(self) -> bool:
        """Kiểm tra xem đơn hàng có ở trạng thái cho phép sửa/thêm/xóa sản phẩm hay không."""
        return self.status in [OrderStatus.PENDING, OrderStatus.CONFIRMED]


class OrderItem(models.Model):
    """
    Sản phẩm trong đơn hàng.
    Lưu ý SOA: Chỉ lưu `product_id` tham chiếu logic, không tạo khóa ngoại Foreign Key
    trực tiếp đến cơ sở dữ liệu của Product Service.
    """
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Đơn hàng",
    )
    product_id = models.IntegerField(
        db_index=True,
        verbose_name="Mã sản phẩm (Product Service)",
    )
    product_name = models.CharField(
        max_length=255,
        verbose_name="Tên sản phẩm",
    )
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Đơn giá lúc mua (VNĐ)",
    )
    unit_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Giá vốn lúc mua (VNĐ)",
    )
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        verbose_name="Số lượng mua",
    )
    subtotal = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0.00,
        validators=[MinValueValidator(Decimal("0.00"))],
        verbose_name="Thành tiền (VNĐ)",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Ngày thêm vào đơn",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Cập nhật lần cuối",
    )

    class Meta:
        ordering = ["id"]
        verbose_name = "Sản phẩm trong đơn hàng"
        verbose_name_plural = "Danh sách sản phẩm trong đơn hàng"
        unique_together = ("order", "product_id")

    def __str__(self):
        return f"{self.product_name} x {self.quantity} ({self.order.order_code})"

    def save(self, *args, **kwargs):
        self.subtotal = self.unit_price * self.quantity
        super().save(*args, **kwargs)
