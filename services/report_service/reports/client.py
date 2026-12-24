from typing import Any, Dict, List, Optional
import requests
from django.conf import settings


class ExternalServiceError(Exception):
    """Ngoại lệ xảy ra khi Report Service gọi sang Product Service hoặc Order Service."""
    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ProductServiceClient:
    """SOA Client giao tiếp HTTP REST với Dịch vụ Sản phẩm (Port 8001)."""

    def __init__(self, base_url: Optional[str] = None, timeout: int = 5):
        configured = getattr(settings, "PRODUCT_SERVICE_URL", "http://127.0.0.1:8001/api/products")
        self.base_url = (base_url or configured).rstrip("/")
        self.timeout = timeout

    def list_products(self) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/"
        try:
            resp = requests.get(url, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.ConnectionError:
            raise ExternalServiceError(
                f"Không thể kết nối tới Product Service tại {self.base_url}. "
                "Vui lòng đảm bảo Product Service đang chạy trên cổng 8001.",
                status_code=503,
            )
        except requests.exceptions.Timeout:
            raise ExternalServiceError("Quá thời gian chờ kết nối Product Service.", status_code=504)
        except requests.exceptions.RequestException as exc:
            raise ExternalServiceError(f"Lỗi khi truy vấn Product Service: {exc}", status_code=500)


class OrderServiceClient:
    """SOA Client giao tiếp HTTP REST với Dịch vụ Đơn hàng (Port 8002)."""

    def __init__(self, base_url: Optional[str] = None, timeout: int = 5):
        configured = getattr(settings, "ORDER_SERVICE_URL", "http://127.0.0.1:8002/api/orders")
        self.base_url = (base_url or configured).rstrip("/")
        self.timeout = timeout

    def get_order(self, order_id: int) -> Dict[str, Any]:
        try:
            response = requests.get(f"{self.base_url}/{order_id}/", timeout=self.timeout)
            if response.status_code == 404:
                raise ExternalServiceError(f"Không tìm thấy đơn hàng #{order_id}.", 404)
            response.raise_for_status()
            return response.json()
        except requests.Timeout as exc:
            raise ExternalServiceError("Quá thời gian chờ Order Service.", 504) from exc
        except (requests.RequestException, ValueError) as exc:
            raise ExternalServiceError("Không đọc được đơn hàng từ Order Service.", 503) from exc

    def list_orders(self, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        url = f"{self.base_url}/"
        params = {}
        if status_filter:
            params["status"] = status_filter
        try:
            resp = requests.get(url, params=params, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except requests.exceptions.ConnectionError:
            raise ExternalServiceError(
                f"Không thể kết nối tới Order Service tại {self.base_url}. "
                "Vui lòng đảm bảo Order Service đang chạy trên cổng 8002.",
                status_code=503,
            )
        except requests.exceptions.Timeout:
            raise ExternalServiceError("Quá thời gian chờ kết nối Order Service.", status_code=504)
        except requests.exceptions.RequestException as exc:
            raise ExternalServiceError(f"Lỗi khi truy vấn Order Service: {exc}", status_code=500)
