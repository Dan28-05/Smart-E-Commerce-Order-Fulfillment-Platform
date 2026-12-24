from decimal import Decimal
from unittest.mock import patch, MagicMock
from django.db import IntegrityError
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from orders.models import Order, OrderItem, OrderStatus
from orders.client import ProductServiceError

class OrderServiceUnitTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.order = Order.objects.create(
            customer_name="Tran Thi B",
            customer_email="b@example.com",
            customer_phone="0987654321",
            shipping_address="456 Le Duan, Da Nang",
            status=OrderStatus.PENDING,
        )

    def test_order_creation_unit(self):
        self.assertTrue(self.order.order_code.startswith("ORD-"))
        self.assertEqual(self.order.total_amount, Decimal("0.00"))

    @patch("orders.views.ProductServiceClient")
    def test_create_order_with_items_success(self, MockClientClass):
        mock_instance = MockClientClass.return_value
        mock_instance.check_stock.return_value = {
            "product_id": 1,
            "name": "Tai nghe Sony",
            "price": "6990000.00",
            "is_available": True,
            "current_stock": 10,
        }
        mock_instance.reduce_stock.return_value = {"success": True}

        payload = {
            "customer_name": "Nguyen Van A",
            "customer_email": "a@example.com",
            "customer_phone": "0912345678",
            "shipping_address": "123 Nguyen Trai, Ha Noi",
            "items": [{"product_id": 1, "quantity": 2}],
        }
        resp = self.client.post("/api/orders/", payload, format="json")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        data = resp.data
        self.assertEqual(data["customer_name"], "Nguyen Van A")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(Decimal(str(data["total_amount"])), Decimal("13980000.00"))

        mock_instance.check_stock.assert_called_with(product_id=1, quantity=2)
        mock_instance.reduce_stock.assert_called_with(1, 2)

    @patch("orders.views.ProductServiceClient")
    def test_create_order_out_of_stock_fails(self, MockClientClass):
        mock_instance = MockClientClass.return_value
        mock_instance.check_stock.side_effect = ProductServiceError("Không đủ tồn kho")

        payload = {
            "customer_name": "Le Van C",
            "customer_email": "c@example.com",
            "customer_phone": "0933333333",
            "shipping_address": "789 Tran Phu, TP HCM",
            "items": [{"product_id": 2, "quantity": 100}],
        }
        resp = self.client.post("/api/orders/", payload, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Không đủ tồn kho", resp.data["error"])

    @patch("orders.views.ProductServiceClient")
    def test_create_order_restores_stock_when_item_write_fails(self, mock_client_class):
        product_service = mock_client_class.return_value
        product_service.check_stock.return_value = {"name": "Màn hình", "price": "500.00"}
        with patch("orders.views.OrderItem.objects.create", side_effect=IntegrityError("write failed")):
            with self.assertLogs("orders.views", level="ERROR"):
                response = self.client.post(
                    "/api/orders/",
                    {
                        "customer_name": "Khách kiểm thử",
                        "customer_email": "checkout@example.com",
                        "items": [{"product_id": 11, "quantity": 2}],
                    },
                    format="json",
                )
        self.assertEqual(response.status_code, 500)
        product_service.reduce_stock.assert_called_once_with(11, 2)
        product_service.restore_stock.assert_called_once_with(11, 2)
        self.assertFalse(Order.objects.filter(customer_email="checkout@example.com").exists())

    @patch("orders.views.ProductServiceClient")
    def test_create_order_restores_only_confirmed_reductions(self, mock_client_class):
        product_service = mock_client_class.return_value
        product_service.check_stock.return_value = {"name": "Màn hình", "price": "500.00"}
        product_service.reduce_stock.side_effect = [
            {"success": True},
            ProductServiceError("Không đủ tồn kho", status_code=400),
        ]
        response = self.client.post(
            "/api/orders/",
            {
                "customer_name": "Khách kiểm thử",
                "customer_email": "checkout@example.com",
                "items": [{"product_id": 11, "quantity": 2}, {"product_id": 12, "quantity": 1}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        product_service.restore_stock.assert_called_once_with(11, 2)
        self.assertFalse(Order.objects.filter(customer_email="checkout@example.com").exists())

    @patch("orders.views.ProductServiceClient")
    def test_add_item_to_order(self, MockClientClass):
        mock_instance = MockClientClass.return_value
        mock_instance.check_stock.return_value = {
            "product_id": 3,
            "name": "Ban phim Logitech",
            "price": "3490000.00",
            "is_available": True,
        }
        mock_instance.reduce_stock.return_value = {"success": True}

        resp = self.client.post(
            f"/api/orders/{self.order.id}/items/",
            {"product_id": 3, "quantity": 1},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.order.refresh_from_db()
        self.assertEqual(self.order.items.count(), 1)
        self.assertEqual(self.order.total_amount, Decimal("3490000.00"))

    @patch("orders.views.ProductServiceClient")
    def test_update_item_quantity_in_order(self, MockClientClass):
        mock_instance = MockClientClass.return_value
        mock_instance.check_stock.return_value = {"is_available": True}
        mock_instance.reduce_stock.return_value = {"success": True}

        item = OrderItem.objects.create(
            order=self.order,
            product_id=5,
            product_name="Chuot khong day",
            unit_price=Decimal("500000.00"),
            quantity=1,
        )
        self.order.recalculate_total()

        # Tang so luong tu 1 len 3
        resp = self.client.put(
            f"/api/orders/{self.order.id}/items/{item.id}/",
            {"quantity": 3},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        item.refresh_from_db()
        self.assertEqual(item.quantity, 3)
        self.assertEqual(item.subtotal, Decimal("1500000.00"))
        # Check stock duoc goi voi delta = 2
        mock_instance.check_stock.assert_called_with(product_id=5, quantity=2)
        mock_instance.reduce_stock.assert_called_with(product_id=5, quantity=2)

    @patch("orders.views.ProductServiceClient")
    def test_delete_item_from_order_restores_stock(self, MockClientClass):
        mock_instance = MockClientClass.return_value
        mock_instance.restore_stock.return_value = {"success": True}

        item = OrderItem.objects.create(
            order=self.order,
            product_id=7,
            product_name="USB Hub",
            unit_price=Decimal("400000.00"),
            quantity=2,
        )
        self.order.recalculate_total()

        resp = self.client.delete(f"/api/orders/{self.order.id}/items/{item.id}/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(self.order.items.count(), 0)
        self.order.refresh_from_db()
        self.assertEqual(self.order.total_amount, Decimal("0.00"))
        mock_instance.restore_stock.assert_called_with(product_id=7, quantity=2)

    @patch("orders.views.ProductServiceClient")
    def test_cancel_order_restores_stock_for_all_items(self, MockClientClass):
        mock_instance = MockClientClass.return_value
        mock_instance.restore_stock.return_value = {"success": True}

        OrderItem.objects.create(
            order=self.order,
            product_id=1,
            product_name="Product 1",
            unit_price=Decimal("100000.00"),
            quantity=3,
        )
        OrderItem.objects.create(
            order=self.order,
            product_id=2,
            product_name="Product 2",
            unit_price=Decimal("200000.00"),
            quantity=1,
        )

        resp = self.client.patch(
            f"/api/orders/{self.order.id}/status/",
            {"status": "CANCELLED"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, OrderStatus.CANCELLED)
        # Restore stock must be called for both items
        self.assertEqual(mock_instance.restore_stock.call_count, 2)
