import uuid
from decimal import Decimal
from django.db import models
from django.utils import timezone


class ReportType(models.TextChoices):
    SUMMARY = "SUMMARY", "Báo cáo tổng hợp"
    BY_PRODUCT = "BY_PRODUCT", "Báo cáo theo sản phẩm"
    BY_ORDER = "BY_ORDER", "Báo cáo theo đơn hàng"


def generate_report_code() -> str:
    """Sinh mã báo cáo duy nhất, ví dụ REP-20261122-A1B2C3"""
    date_part = timezone.now().strftime("%Y%m%d")
    random_part = uuid.uuid4().hex[:6].upper()
    return f"REP-{date_part}-{random_part}"


class ReportSnapshot(models.Model):
    """
    Lưu trữ bản chụp (snapshot) báo cáo thống kê vào cơ sở dữ liệu riêng của Report Service.
    Giúp tra cứu lịch sử báo cáo, đối chiếu theo thời điểm ngay cả khi các service khác bảo trì.
    """
    report_code = models.CharField(
        max_length=64,
        unique=True,
        default=generate_report_code,
        editable=False,
        db_index=True,
        verbose_name="Mã báo cáo",
    )
    report_type = models.CharField(
        max_length=32,
        choices=ReportType.choices,
        default=ReportType.SUMMARY,
        db_index=True,
        verbose_name="Loại báo cáo",
    )
    filter_status = models.CharField(
        max_length=32,
        blank=True,
        default="",
        verbose_name="Bộ lọc trạng thái đơn",
    )
    total_stock_quantity = models.PositiveIntegerField(
        default=0,
        verbose_name="Tổng số lượng hàng tồn",
    )
    total_sold_quantity = models.PositiveIntegerField(
        default=0,
        verbose_name="Tổng số lượng hàng đã bán",
    )
    total_revenue = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Tổng doanh thu (VNĐ)",
    )
    total_cost = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Tổng chi phí (VNĐ)",
    )
    total_profit = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Tổng lợi nhuận (VNĐ)",
    )
    payload = models.JSONField(
        default=dict,
        verbose_name="Dữ liệu chi tiết báo cáo",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name="Thời điểm lập báo cáo",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Bản lưu báo cáo"
        verbose_name_plural = "Danh sách bản lưu báo cáo"

    def __str__(self):
        return f"{self.report_code} ({self.get_report_type_display()}) - Lợi nhuận: {self.total_profit}"


def generate_order_report_code() -> str:
    """Sinh mã báo cáo đơn hàng duy nhất, ví dụ OREP-20261214-A1B2C3"""
    date_part = timezone.now().strftime("%Y%m%d")
    random_part = uuid.uuid4().hex[:6].upper()
    return f"OREP-{date_part}-{random_part}"


class OrderReport(models.Model):
    """
    Báo cáo thống kê theo đơn hàng (tạo qua POST /reports/orders, xem qua GET /reports/orders & /reports/orders/:id).
    Lưu độc lập trong report_db.sqlite3.
    """
    report_code = models.CharField(
        max_length=64,
        unique=True,
        default=generate_order_report_code,
        editable=False,
        db_index=True,
        verbose_name="Mã báo cáo đơn hàng",
    )
    order_id = models.IntegerField(
        null=True,
        blank=True,
        db_index=True,
        verbose_name="ID đơn hàng (Order Service)",
    )
    order_code = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="Mã đơn hàng",
    )
    customer_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Tên khách hàng",
    )
    customer_email = models.EmailField(
        blank=True,
        default="",
        verbose_name="Email khách hàng",
    )
    order_status = models.CharField(
        max_length=32,
        default="COMPLETED",
        verbose_name="Trạng thái đơn hàng",
    )
    total_sold = models.PositiveIntegerField(
        default=0,
        verbose_name="Tổng số lượng đã bán",
    )
    revenue = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Tổng doanh thu (VNĐ)",
    )
    cost = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Tổng chi phí vốn (VNĐ)",
    )
    profit = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Lợi nhuận (VNĐ)",
    )
    profit_margin_percent = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Tỷ suất lợi nhuận (%)",
    )
    items = models.JSONField(
        default=list,
        verbose_name="Chi tiết sản phẩm trong báo cáo",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name="Thời điểm tạo báo cáo",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Cập nhật lần cuối",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Báo cáo đơn hàng"
        verbose_name_plural = "Danh sách báo cáo đơn hàng"

    def __str__(self):
        return f"{self.report_code} (Order #{self.order_id}) - Doanh thu: {self.revenue}"


class ProductReport(models.Model):
    """
    Báo cáo thống kê lũy kế theo từng sản phẩm (tạo/cập nhật qua POST /reports/products,
    tra cứu qua GET /reports/products & /reports/products/:id).
    """
    product_id = models.IntegerField(
        unique=True,
        db_index=True,
        verbose_name="ID sản phẩm (Product Service)",
    )
    product_name = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="Tên sản phẩm",
    )
    sku = models.CharField(
        max_length=64,
        blank=True,
        default="",
        verbose_name="Mã SKU",
    )
    total_sold = models.PositiveIntegerField(
        default=0,
        verbose_name="Tổng số lượng đã bán",
    )
    revenue = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Tổng doanh thu (VNĐ)",
    )
    cost = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Tổng chi phí vốn (VNĐ)",
    )
    profit = models.DecimalField(
        max_digits=16,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Lợi nhuận (VNĐ)",
    )
    profit_margin_percent = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Tỷ suất lợi nhuận (%)",
    )
    orders_count = models.PositiveIntegerField(
        default=0,
        verbose_name="Số lượt đơn đã ghi nhận",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Ngày ghi nhận đầu tiên",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        db_index=True,
        verbose_name="Cập nhật lần cuối",
    )

    class Meta:
        ordering = ["-revenue", "product_id"]
        verbose_name = "Báo cáo sản phẩm"
        verbose_name_plural = "Danh sách báo cáo sản phẩm"

    def __str__(self):
        return f"Product #{self.product_id} ({self.product_name}) - Đã bán: {self.total_sold}"
