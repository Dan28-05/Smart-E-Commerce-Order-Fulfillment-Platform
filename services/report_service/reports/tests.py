from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from reports.client import ExternalServiceError
from reports.models import ReportSnapshot, ReportType

MOCK_PRODUCTS = [
    {
        "id": 1,
        "sku": "SP-01",
        "name": "Laptop Dell",
        "price": "20000000.00",
        "cost_price": "15000000.00",
        "stock_quantity": 8,
        "is_active": True,
    },
    {
        "id": 2,
        "sku": "SP-02",
        "name": "Chuột không dây",
        "price": "500000.00",
        "cost_price": "300000.00",
        "stock_quantity": 15,
        "is_active": True,
    },
]

MOCK_ORDERS = [
    {
        "id": 10,
        "order_code": "ORD-001",
        "customer_name": "Nguyễn Văn A",
        "status": "DELIVERED",
        "status_display": "Đã giao hàng",
        "created_at": "2026-11-22T10:00:00Z",
        "items": [
            {
                "product_id": 1,
                "product_name": "Laptop Dell",
                "unit_price": "20000000.00",
                "unit_cost": "15000000.00",
                "quantity": 2,
                "subtotal": "40000000.00",
            },
            {
                "product_id": 2,
                "product_name": "Chuột không dây",
                "unit_price": "500000.00",
                "unit_cost": "300000.00",
                "quantity": 3,
                "subtotal": "1500000.00",
            },
        ],
    },
    {
        "id": 11,
        "order_code": "ORD-002",
        "customer_name": "Trần Thị B (Hủy)",
        "status": "CANCELLED",
        "status_display": "Đã hủy",
        "created_at": "2026-11-22T11:00:00Z",
        "items": [
            {
                "product_id": 1,
                "product_name": "Laptop Dell",
                "unit_price": "20000000.00",
                "unit_cost": "15000000.00",
                "quantity": 1,
                "subtotal": "20000000.00",
            },
        ],
    },
]


class ReportServiceUnitTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    @patch("reports.services.OrderServiceClient.list_orders", return_value=MOCK_ORDERS)
    @patch("reports.services.ProductServiceClient.list_products", return_value=MOCK_PRODUCTS)
    def test_summary_report(self, _mock_products, _mock_orders):
        resp = self.client.get("/api/reports/summary/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.data
        # Hàng tồn: 8 + 15 = 23
        self.assertEqual(data["total_stock_quantity"], 23)
        # Hàng đã bán (không tính đơn CANCELLED): 2 + 3 = 5
        self.assertEqual(data["total_sold_quantity"], 5)
        # Doanh thu: 40,000,000 + 1,500,000 = 41,500,000
        self.assertEqual(Decimal(data["total_revenue"]), Decimal("41500000.00"))
        # Chi phí: (2 * 15,000,000) + (3 * 300,000) = 30,900,000
        self.assertEqual(Decimal(data["total_cost"]), Decimal("30900000.00"))
        # Lợi nhuận: 41,500,000 - 30,900,000 = 10,600,000
        self.assertEqual(Decimal(data["total_profit"]), Decimal("10600000.00"))
        self.assertEqual(data["cancelled_orders_count"], 1)

    @patch("reports.services.OrderServiceClient.list_orders", return_value=MOCK_ORDERS)
    @patch("reports.services.ProductServiceClient.list_products", return_value=MOCK_PRODUCTS)
    def test_product_report(self, _mock_products, _mock_orders):
        resp = self.client.get("/api/reports/products/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data["products"]), 2)
        p1 = next(p for p in resp.data["products"] if p["product_id"] == 1)
        self.assertEqual(p1["stock_quantity"], 8)
        self.assertEqual(p1["sold_quantity"], 2)
        self.assertEqual(Decimal(p1["revenue"]), Decimal("40000000.00"))
        self.assertEqual(Decimal(p1["cost"]), Decimal("30000000.00"))
        self.assertEqual(Decimal(p1["profit"]), Decimal("10000000.00"))

    @patch("reports.services.OrderServiceClient.list_orders", return_value=MOCK_ORDERS)
    @patch("reports.services.ProductServiceClient.list_products", return_value=MOCK_PRODUCTS)
    def test_order_report(self, _mock_products, _mock_orders):
        resp = self.client.get("/api/reports/orders/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data["orders"]), 1)
        ord1 = resp.data["orders"][0]
        self.assertEqual(ord1["order_code"], "ORD-001")
        self.assertEqual(ord1["total_items_quantity"], 5)
        self.assertEqual(Decimal(ord1["revenue"]), Decimal("41500000.00"))
        self.assertEqual(Decimal(ord1["cost"]), Decimal("30900000.00"))
        self.assertEqual(Decimal(ord1["profit"]), Decimal("10600000.00"))

    @patch("reports.services.OrderServiceClient.list_orders", return_value=MOCK_ORDERS)
    @patch("reports.services.ProductServiceClient.list_products", return_value=MOCK_PRODUCTS)
    def test_snapshot_lifecycle(self, _mock_products, _mock_orders):
        # Generate & save snapshot into report_db.sqlite3
        gen_resp = self.client.post(
            "/api/reports/snapshots/generate/",
            {"report_type": ReportType.BY_PRODUCT},
            format="json",
        )
        self.assertEqual(gen_resp.status_code, status.HTTP_201_CREATED)
        snap_id = gen_resp.data["id"]
        self.assertEqual(ReportSnapshot.objects.count(), 1)
        self.assertEqual(Decimal(gen_resp.data["total_profit"]), Decimal("10600000.00"))

        # List snapshots
        list_resp = self.client.get("/api/reports/snapshots/")
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_resp.data), 1)

        # Delete snapshot
        del_resp = self.client.delete(f"/api/reports/snapshots/{snap_id}/")
        self.assertEqual(del_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(ReportSnapshot.objects.count(), 0)

    @patch(
        "reports.services.ProductServiceClient.list_products",
        side_effect=ExternalServiceError("Product Service offline", status_code=503),
    )
    def test_external_service_unavailable(self, _mock_products):
        resp = self.client.get("/api/reports/summary/")
        self.assertEqual(resp.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn("Product Service offline", resp.data["error"])
