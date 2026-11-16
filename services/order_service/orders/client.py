import logging
from typing import Any, Dict
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class ProductServiceError(Exception):
    """Ngoại lệ xảy ra khi giao tiếp với Dịch vụ Quản lý Sản phẩm (Product Service)."""
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ProductServiceClient:
    """
    SOA Client giao tiếp qua REST API (HTTP) với Dịch vụ Quản lý Sản phẩm (Product Service).
    Đảm bảo tính độc lập giữa các dịch vụ theo chuẩn kiến trúc SOA.
    """

    def __init__(self, base_url: str = None, timeout: int = 5):
        configured_url = getattr(settings, "PRODUCT_SERVICE_URL", "http://127.0.0.1:8001/api/products")
        self.base_url = (base_url or configured_url).rstrip("/")
        self.timeout = timeout

    def get_product(self, product_id: int) -> Dict[str, Any]:
        """
        Lấy thông tin chi tiết một sản phẩm từ Product Service.
        """
        url = f"{self.base_url}/{product_id}/"
        try:
            response = requests.get(url, timeout=self.timeout)
            if response.status_code == 404:
                raise ProductServiceError(
                    f"Sản phẩm có ID {product_id} không tồn tại trong hệ thống sản phẩm.",
                    status_code=404,
                )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.ConnectionError:
            raise ProductServiceError(
                f"Không thể kết nối tới Dịch vụ Sản phẩm (Product Service) tại {self.base_url}. "
                "Vui lòng đảm bảo Dịch vụ Sản phẩm đang hoạt động trên cổng 8001.",
                status_code=503,
            )
        except requests.exceptions.Timeout:
            raise ProductServiceError(
                "Yêu cầu tới Dịch vụ Sản phẩm bị quá thời gian chờ (timeout).",
                status_code=504,
            )
        except requests.exceptions.RequestException as e:
            raise ProductServiceError(
                f"Lỗi khi truy vấn thông tin sản phẩm {product_id}: {str(e)}",
                status_code=500,
            )

    def check_stock(self, product_id: int, quantity: int) -> Dict[str, Any]:
        """
        Kiểm tra số lượng tồn kho của một sản phẩm từ Product Service.
        Gọi endpoint: GET /api/products/{id}/check-stock/?quantity={quantity}
        """
        url = f"{self.base_url}/{product_id}/check-stock/"
        try:
            response = requests.get(url, params={"quantity": quantity}, timeout=self.timeout)
            if response.status_code == 404:
                raise ProductServiceError(
                    f"Sản phẩm có ID {product_id} không tồn tại.",
                    status_code=404,
                )
            if response.status_code == 400:
                err_data = response.json()
                raise ProductServiceError(
                    err_data.get("error", f"Lỗi kiểm tra tồn kho cho sản phẩm {product_id}"),
                    status_code=400,
                )
            response.raise_for_status()
            data = response.json()
            if not data.get("is_available", False):
                raise ProductServiceError(
                    f"Sản phẩm '{data.get('name')}' (ID: {product_id}) không đủ tồn kho. "
                    f"Hiện có: {data.get('current_stock')}, Yêu cầu: {quantity}.",
                    status_code=400,
                )
            return data
        except requests.exceptions.ConnectionError:
            raise ProductServiceError(
                f"Không thể kết nối tới Dịch vụ Sản phẩm (Product Service) tại {self.base_url}.",
                status_code=503,
            )
        except requests.exceptions.Timeout:
            raise ProductServiceError(
                "Quá thời gian kết nối tới Dịch vụ Sản phẩm.",
                status_code=504,
            )

    def reduce_stock(self, product_id: int, quantity: int) -> Dict[str, Any]:
        """
        Trừ số lượng tồn kho trên Product Service khi đặt hàng hoặc thêm sản phẩm vào đơn.
        Gọi endpoint: POST /api/products/{id}/reduce-stock/
        """
        url = f"{self.base_url}/{product_id}/reduce-stock/"
        try:
            response = requests.post(url, json={"quantity": quantity}, timeout=self.timeout)
            if response.status_code == 404:
                raise ProductServiceError(
                    f"Sản phẩm có ID {product_id} không tồn tại để trừ kho.",
                    status_code=404,
                )
            if response.status_code == 400:
                err_data = response.json()
                raise ProductServiceError(
                    err_data.get("error", f"Không thể trừ kho cho sản phẩm {product_id}."),
                    status_code=400,
                )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.ConnectionError:
            raise ProductServiceError(
                f"Không thể kết nối tới Dịch vụ Sản phẩm để trừ tồn kho.",
                status_code=503,
            )
        except requests.exceptions.RequestException as e:
            raise ProductServiceError(
                f"Lỗi khi trừ kho sản phẩm {product_id}: {str(e)}",
                status_code=500,
            )

    def restore_stock(self, product_id: int, quantity: int) -> Dict[str, Any]:
        """
        Hoàn trả số lượng tồn kho trên Product Service khi hủy đơn hoặc xóa sản phẩm khỏi đơn.
        Gọi endpoint: POST /api/products/{id}/restore-stock/
        """
        url = f"{self.base_url}/{product_id}/restore-stock/"
        try:
            response = requests.post(url, json={"quantity": quantity}, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.ConnectionError:
            logger.error(f"Cảnh báo: Không thể kết nối tới Dịch vụ Sản phẩm để hoàn trả {quantity} cho sản phẩm {product_id}")
            raise ProductServiceError(
                f"Không thể kết nối tới Dịch vụ Sản phẩm để hoàn tồn kho.",
                status_code=503,
            )
        except requests.exceptions.RequestException as e:
            logger.error(f"Lỗi khi hoàn tồn kho sản phẩm {product_id}: {str(e)}")
            raise ProductServiceError(
                f"Lỗi khi hoàn kho sản phẩm {product_id}: {str(e)}",
                status_code=500,
            )
