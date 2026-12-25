"""
Kiểm thử tự động End-to-End cho Quy trình Bán hàng SOA (5 bước theo đề bài) + Swagger UI + CORS:
  1. GET  localhost:8001/products
  2. POST localhost:8002/orders
     POST localhost:8002/order_items
     PUT  localhost:8001/products/:id (cập nhật lại số lượng tồn kho, KHÔNG bị trừ 2 lần)
  3. PUT  localhost:8002/orders/:id ({"status": "completed"})
  4. POST localhost:8003/reports/orders
     POST localhost:8003/reports/products
  5. GET  localhost:8003/reports/orders & /reports/orders/:id
     GET  localhost:8003/reports/products & /reports/products/:id
  6. Kiểm tra Swagger UI (/swagger/) & OpenAPI Schema (/api/schema/) & CORS trên cả 3 service.
"""
import os
import sys
import time
import subprocess
from decimal import Decimal
import requests

PRODUCT_URL = "http://127.0.0.1:8001"
ORDER_URL = "http://127.0.0.1:8002"
REPORT_URL = "http://127.0.0.1:8003"


def wait_for_service(url: str, name: str, max_retries: int = 20) -> bool:
    for _ in range(max_retries):
        try:
            r = requests.get(url, timeout=1)
            if r.status_code == 200:
                print(f"[OK] {name} ready at {url}")
                return True
        except requests.exceptions.RequestException:
            time.sleep(0.75)
    print(f"[FAIL] Cannot connect to {name} at {url}")
    return False


def check_coordinated_checkout(products):
    """Kiểm tra checkout qua Order Service và hoàn kho qua HTTP thật."""
    url = f"{ORDER_URL}/api/orders/"
    payload = {
        "customer_name": "Khách kiểm thử checkout SOA",
        "customer_email": "checkout-soa@example.com",
    }

    def stock(product_id):
        response = requests.get(f"{PRODUCT_URL}/products/{product_id}", timeout=5)
        assert response.status_code == 200, response.text
        return response.json()["stock_quantity"]

    items = [{"product_id": p["id"], "quantity": 1} for p in products]
    created = requests.post(url, json={**payload, "items": items}, timeout=10)
    assert created.status_code == 201, created.text
    order = created.json()
    try:
        assert order["status"] == "PENDING"
        assert [(item["product_id"], item["quantity"]) for item in order["items"]] == [
            (item["product_id"], item["quantity"]) for item in items
        ]
        assert Decimal(order["total_amount"]) == sum(Decimal(p["price"]) for p in products)
        for product in products:
            assert stock(product["id"]) == product["stock_quantity"] - 1
    finally:
        deleted = requests.delete(f"{url}{order['id']}/", timeout=10)
        assert deleted.status_code == 200, deleted.text

    for product in products:
        assert stock(product["id"]) == product["stock_quantity"]
    print("  [OK] POST /api/orders/ tạo đủ mặt hàng, tính giá và trừ tồn kho đúng một lần")

    product = products[0]
    before = requests.get(url, timeout=5)
    assert before.status_code == 200, before.text
    # Mỗi dòng đủ kho khi kiểm tra riêng. Dòng thứ hai bị từ chối sau khi dòng đầu đã trừ kho.
    rejected = requests.post(
        url,
        json={
            **payload,
            "items": [
                {"product_id": product["id"], "quantity": 1},
                {"product_id": product["id"], "quantity": product["stock_quantity"]},
            ],
        },
        timeout=10,
    )
    assert rejected.status_code == 400, rejected.text
    assert "Không đủ tồn kho" in rejected.json()["error"], rejected.text
    assert stock(product["id"]) == product["stock_quantity"], "Tồn kho chưa được hoàn sau lỗi"
    after = requests.get(url, timeout=5)
    assert after.status_code == 200, after.text
    assert {order["id"] for order in after.json()} == {order["id"] for order in before.json()}
    print("  [OK] Hết kho sau khi đã trừ một phần: hoàn kho và không lưu đơn lỗi")
    return order["id"]


def run_workflow_test() -> bool:
    report_session = requests.Session()
    token = os.environ.get("REPORT_ACCESS_TOKEN")
    if not token:
        print("[FAIL] Cần đặt REPORT_ACCESS_TOKEN bằng access token của dịch vụ bài 2.")
        return False
    report_session.headers["Authorization"] = f"Bearer {token}"
    base_dir = os.path.dirname(os.path.abspath(__file__))
    procs = [
        subprocess.Popen(
            [sys.executable, "manage.py", "runserver", "8001", "--noreload"],
            cwd=os.path.join(base_dir, "product_service"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ),
        subprocess.Popen(
            [sys.executable, "manage.py", "runserver", "8002", "--noreload"],
            cwd=os.path.join(base_dir, "order_service"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ),
        subprocess.Popen(
            [sys.executable, "manage.py", "runserver", "8003", "--noreload"],
            cwd=os.path.join(base_dir, "report_service"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ),
    ]

    try:
        if not wait_for_service(PRODUCT_URL, "Product Service"):
            return False
        if not wait_for_service(ORDER_URL, "Order Service"):
            return False
        if not wait_for_service(REPORT_URL, "Report Service"):
            return False

        # 0. Kiểm tra Swagger UI & CORS trên cả 3 service
        print("\n[0] Kiểm tra Swagger UI, OpenAPI Schema & CORS headers...")
        for name, base in [("Product", PRODUCT_URL), ("Order", ORDER_URL), ("Report", REPORT_URL)]:
            sw = requests.get(f"{base}/swagger/")
            assert sw.status_code == 200, f"{name} Swagger failed: {sw.status_code}"
            sc = requests.get(f"{base}/api/schema/")
            assert sc.status_code == 200, f"{name} Schema failed: {sc.status_code}"
            cors = requests.get(f"{base}/", headers={"Origin": "http://localhost:8000"})
            assert cors.headers.get("Access-Control-Allow-Origin") == "*", f"{name} missing CORS header"
            print(f"  [OK] {name}: /swagger/ (200), /api/schema/ (200), CORS=*")

        # 1. Bước 1: Chọn sản phẩm từ Product Service (GET /products)
        print("\n[1] GET localhost:8001/products ...")
        p_resp = requests.get(f"{PRODUCT_URL}/products")
        assert p_resp.status_code == 200, p_resp.text
        products = p_resp.json()
        assert len(products) >= 2, "Cần ít nhất 2 sản phẩm mẫu (chạy python services/seed_data.py)"
        p1, p2 = products[0], products[1]
        p1_stock_before = p1["stock_quantity"]
        p2_stock_before = p2["stock_quantity"]
        assert p1_stock_before >= 2 and p2_stock_before >= 1, "Tồn kho mẫu không đủ để test"
        print(f"  [OK] Chọn SP1 #{p1['id']} ({p1['name']}, tồn={p1_stock_before}) & SP2 #{p2['id']} ({p2['name']}, tồn={p2_stock_before})")
        print("\n[Checkout SOA] Kiểm tra đặt hàng một lần trước luồng demo...")
        deleted_order_id = check_coordinated_checkout((p1, p2))

        # 2a. Bước 2: Tạo đơn hàng (POST /orders) chỉ với customer_name & customer_email
        print("\n[2a] POST localhost:8002/orders ...")
        o_resp = requests.post(
            f"{ORDER_URL}/orders",
            json={
                "customer_name": "Lê Minh Hoàng",
                "customer_email": "hoang.le@example.com",
            },
        )
        assert o_resp.status_code == 201, o_resp.text
        order = o_resp.json()
        order_id = order["id"]
        assert order["status"] == "PENDING"
        print(f"  [OK] Đã tạo đơn #{order_id} ({order['order_code']})")

        # 2b. Thêm sản phẩm vào đơn hàng (POST /order_items)
        print("\n[2b] POST localhost:8002/order_items ...")
        qty1, qty2 = 2, 1
        unit_price1 = Decimal(str(p1["price"]))
        unit_price2 = Decimal(str(p2["price"]))
        cost_price1 = Decimal(str(p1["cost_price"]))
        cost_price2 = Decimal(str(p2["cost_price"]))

        oi_resp = requests.post(
            f"{ORDER_URL}/order_items",
            json={
                "order_id": order_id,
                "items": [
                    {"product_id": p1["id"], "quantity": qty1, "unit_price": str(unit_price1)},
                    {"product_id": p2["id"], "quantity": qty2, "unit_price": str(unit_price2)},
                ],
            },
        )
        assert oi_resp.status_code == 201, oi_resp.text
        oi_data = oi_resp.json()
        expected_total = unit_price1 * qty1 + unit_price2 * qty2
        assert Decimal(oi_data["order_total"]) == expected_total
        # Xác minh POST /order_items KHÔNG tự động trừ kho (tránh trừ 2 lần)
        p1_mid = requests.get(f"{PRODUCT_URL}/products/{p1['id']}").json()
        assert p1_mid["stock_quantity"] == p1_stock_before, "Lỗi: POST /order_items không nên tự trừ kho!"
        print(f"  [OK] Đã thêm 2 mặt hàng, tổng tiền = {expected_total:,.0f} đ (chưa trừ kho trước PUT /products/:id)")

        # 2c. Cập nhật lại số lượng sản phẩm trên Product Service (PUT /products/:id)
        print("\n[2c] PUT localhost:8001/products/:id ...")
        u1 = requests.put(f"{PRODUCT_URL}/products/{p1['id']}", json={"stock_quantity": p1_stock_before - qty1})
        u2 = requests.put(f"{PRODUCT_URL}/products/{p2['id']}", json={"stock_quantity": p2_stock_before - qty2})
        assert u1.status_code == 200 and u1.json()["stock_quantity"] == p1_stock_before - qty1
        assert u2.status_code == 200 and u2.json()["stock_quantity"] == p2_stock_before - qty2
        print(f"  [OK] Cập nhật tồn kho SP#{p1['id']}: {p1_stock_before} -> {u1.json()['stock_quantity']}")
        print(f"  [OK] Cập nhật tồn kho SP#{p2['id']}: {p2_stock_before} -> {u2.json()['stock_quantity']}")

        # 3. Bước 3: Cập nhật trạng thái đơn hàng khi thanh toán & vận chuyển (PUT /orders/:id)
        print("\n[3] PUT localhost:8002/orders/:id (status='completed') ...")
        st_resp = requests.put(f"{ORDER_URL}/orders/{order_id}", json={"status": "completed"})
        assert st_resp.status_code == 200, st_resp.text
        st_data = st_resp.json()
        assert st_data["status"] == "COMPLETED"
        assert st_data["payment_status"] == "PAID"
        assert st_data["shipping_status"] == "DELIVERED"
        print(f"  [OK] Đơn #{order_id} đã chuyển -> status={st_data['status']}, payment={st_data['payment_status']}, shipping={st_data['shipping_status']}")

        # 4. Bước 4: Tạo báo cáo đơn hàng & báo cáo sản phẩm (POST /reports/orders & POST /reports/products)
        assert requests.get(f"{REPORT_URL}/reports/orders", timeout=5).status_code == 401
        assert requests.get(
            f"{REPORT_URL}/reports/orders",
            headers={"Authorization": "Bearer invalid"},
            timeout=5,
        ).status_code == 401
        print("  [OK] Report Service từ chối yêu cầu thiếu token hoặc token sai")

        orders_report_url = f"{REPORT_URL}/reports/orders"
        products_report_url = f"{REPORT_URL}/reports/products"
        for url in (orders_report_url, products_report_url):
            unauthorized = requests.post(url, json={"order_id": order_id}, timeout=5)
            assert unauthorized.status_code == 401, unauthorized.text
            missing_order = report_session.post(url, json={"order_id": deleted_order_id}, timeout=10)
            assert missing_order.status_code == 404, missing_order.text
        print("  [OK] Cả hai API tạo báo cáo yêu cầu token và trả 404 khi Order Service không tìm thấy đơn")

        # Dữ liệu khác với đơn đã lưu để xác minh nguồn số liệu của Report Service.
        report_payload = {
            "order_id": order_id,
            "items": [{"product_id": p1["id"], "total_sold": 999, "revenue": "1.00", "cost": "0.00"}],
        }
        print("\n[4a] POST localhost:8003/reports/orders ...")
        ro_resp = report_session.post(
            orders_report_url,
            json=report_payload,
        )
        assert ro_resp.status_code == 201, ro_resp.text
        order_report = ro_resp.json()
        order_report_id = order_report["id"]
        expected_cost = cost_price1 * qty1 + cost_price2 * qty2
        assert order_report["order_id"] == order_id
        assert order_report["total_sold"] == qty1 + qty2
        assert Decimal(order_report["revenue"]) == expected_total
        assert Decimal(order_report["cost"]) == expected_cost
        assert Decimal(order_report["profit"]) == expected_total - expected_cost
        print(f"  [OK] Đã lưu báo cáo đơn #{order_report_id} ({order_report['report_code']}), lợi nhuận = {Decimal(order_report['profit']):,.0f} đ")

        # Xác minh chống trùng lặp báo cáo cho cùng 1 order_id
        dup_resp = report_session.post(
            f"{REPORT_URL}/reports/orders",
            json={"order_id": order_id},
        )
        assert dup_resp.status_code == 409, f"Expected 409 on duplicate order_id, got {dup_resp.status_code}"
        print("  [OK] Chống trùng lặp báo cáo cùng order_id (409 Conflict)")

        print("\n[4b] POST localhost:8003/reports/products ...")
        old_reports = report_session.get(products_report_url, timeout=10)
        assert old_reports.status_code == 200, old_reports.text
        products_before = {row["product_id"]: row for row in old_reports.json()["reports"]}
        rp_resp = report_session.post(products_report_url, json=report_payload, timeout=10)
        assert rp_resp.status_code == 201, rp_resp.text
        product_reports = {row["product_id"]: row for row in rp_resp.json()["reports"]}
        assert set(product_reports) == {p1["id"], p2["id"]}
        for product, quantity, unit_price, unit_cost in (
            (p1, qty1, unit_price1, cost_price1),
            (p2, qty2, unit_price2, cost_price2),
        ):
            previous = products_before.get(product["id"], {})
            current = product_reports[product["id"]]
            assert current["total_sold"] - previous.get("total_sold", 0) == quantity
            assert Decimal(current["revenue"]) - Decimal(previous.get("revenue", "0")) == unit_price * quantity
            assert Decimal(current["cost"]) - Decimal(previous.get("cost", "0")) == unit_cost * quantity
            assert Decimal(current["profit"]) == Decimal(current["revenue"]) - Decimal(current["cost"])
            assert current["current_stock"] == product["stock_quantity"] - quantity
        print("  [OK] Báo cáo dùng số liệu Order Service và tồn kho thực tế từ Product Service")

        # 5. Bước 5: Thống kê bán hàng (GET /reports/orders, /orders/:id, /products, /products/:id)
        print("\n[5] Kiểm tra bộ 4 API Thống kê bán hàng...")
        g_orders = report_session.get(f"{REPORT_URL}/reports/orders")
        assert g_orders.status_code == 200 and g_orders.json()["count"] >= 1

        g_order_detail = report_session.get(f"{REPORT_URL}/reports/orders/{order_report_id}")
        assert g_order_detail.status_code == 200 and g_order_detail.json()["id"] == order_report_id

        g_prods = report_session.get(f"{REPORT_URL}/reports/products")
        assert g_prods.status_code == 200 and g_prods.json()["count"] >= 2

        g_prod_detail = report_session.get(f"{REPORT_URL}/reports/products/{p1['id']}")
        assert g_prod_detail.status_code == 200 and g_prod_detail.json()["product_id"] == p1["id"]
        print(
            f"  [OK] GET /reports/orders ({g_orders.json()['count']} đơn), "
            f"GET /reports/orders/{order_report_id}, "
            f"GET /reports/products ({g_prods.json()['count']} SP), "
            f"GET /reports/products/{p1['id']}"
        )

        # Khôi phục lại tồn kho ban đầu để DB sạch đẹp cho demo
        requests.put(f"{PRODUCT_URL}/products/{p1['id']}", json={"stock_quantity": p1_stock_before})
        requests.put(f"{PRODUCT_URL}/products/{p2['id']}", json={"stock_quantity": p2_stock_before})

        print("\n[SOA] Dừng Order Service và kiểm tra các service còn lại...")
        order_process = procs[1]
        order_process.terminate()
        order_process.wait(timeout=5)

        products_after_shutdown = requests.get(f"{PRODUCT_URL}/products", timeout=5)
        assert products_after_shutdown.status_code == 200, products_after_shutdown.text
        saved_report = report_session.get(f"{orders_report_url}/{order_report_id}", timeout=10)
        assert saved_report.status_code == 200, saved_report.text
        assert saved_report.json()["order_id"] == order_id

        blocked_report = report_session.post(products_report_url, json={"order_id": order_id}, timeout=10)
        assert blocked_report.status_code == 503, blocked_report.text
        print("  [OK] Product Service và báo cáo đã lưu vẫn truy cập được khi Order Service dừng")
        print("  [OK] Tạo báo cáo mới qua Order Service đang dừng trả 503")

        print("\n============================================================")
        print("  PASS 100%: TOÀN BỘ QUY TRÌNH BÁN HÀNG SOA + SWAGGER + CORS")
        print("============================================================\n")
        return True
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(timeout=3)
            except Exception:
                p.kill()


if __name__ == "__main__":
    ok = run_workflow_test()
    sys.exit(0 if ok else 1)
