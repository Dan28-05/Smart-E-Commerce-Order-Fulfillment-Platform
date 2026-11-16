from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status
from products.models import Product

class ProductServiceTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.product = Product.objects.create(
            sku="TEST-LAPTOP",
            name="Laptop Gaming Pro",
            price=20000000.00,
            stock_quantity=10,
            is_active=True,
        )

    def test_product_crud(self):
        # List products
        resp = self.client.get("/api/products/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 1)

        # Retrieve product
        resp = self.client.get(f"/api/products/{self.product.id}/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["sku"], "TEST-LAPTOP")

    def test_check_stock_available(self):
        resp = self.client.get(f"/api/products/{self.product.id}/check-stock/?quantity=5")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data["is_available"])
        self.assertEqual(resp.data["current_stock"], 10)

    def test_check_stock_exceeded(self):
        resp = self.client.get(f"/api/products/{self.product.id}/check-stock/?quantity=15")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertFalse(resp.data["is_available"])

    def test_reduce_stock_success(self):
        resp = self.client.post(f"/api/products/{self.product.id}/reduce-stock/", {"quantity": 4}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 6)

    def test_reduce_stock_insufficient(self):
        resp = self.client.post(f"/api/products/{self.product.id}/reduce-stock/", {"quantity": 12}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 10)

    def test_restore_stock(self):
        resp = self.client.post(f"/api/products/{self.product.id}/restore-stock/", {"quantity": 5}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock_quantity, 15)
