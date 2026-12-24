"""
Test kiểm thử tích hợp toàn diện kiến trúc SOA giữa Product Service (Port 8001) và Order Service (Port 8002).
Kiểm tra luồng hoạt động qua mạng (HTTP REST API) giữa 2 cổng và 2 cơ sở dữ liệu riêng biệt.
"""
import os
import sys
import time
import subprocess
import requests

PRODUCT_SERVICE_PORT = 8001
ORDER_SERVICE_PORT = 8002
REPORT_SERVICE_PORT = 8003

PRODUCT_URL = f"http://127.0.0.1:{PRODUCT_SERVICE_PORT}"
ORDER_URL = f"http://127.0.0.1:{ORDER_SERVICE_PORT}"
REPORT_URL = f"http://127.0.0.1:{REPORT_SERVICE_PORT}"

def wait_for_service(url, name, max_retries=15):
    print(f"⏳ Đang chờ {name} khởi động tại {url}...")
    for _ in range(max_retries):
        try:
            r = requests.get(url, timeout=1)
            if r.status_code == 200:
                print(f"✅ {name} đã sẵn sàng!")
                return True
        except requests.exceptions.RequestException:
            time.sleep(1)
    print(f"❌ Không thể kết nối tới {name} sau {max_retries} giây.")
    return False

def run_integration_test():
    report_session = requests.Session()
    token = os.environ.get("REPORT_ACCESS_TOKEN")
    if not token:
        print("Cần đặt REPORT_ACCESS_TOKEN bằng access token của dịch vụ bài 2.")
        return False
    report_session.headers["Authorization"] = f"Bearer {token}"
    base_dir = os.path.dirname(os.path.abspath(__file__))
    product_dir = os.path.join(base_dir, "product_service")
    order_dir = os.path.join(base_dir, "order_service")
    report_dir = os.path.join(base_dir, "report_service")

    # Khởi động Product Service (Port 8001)
    print("🚀 Đang khởi chạy Product Service trên cổng 8001...")
    p_proc = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", str(PRODUCT_SERVICE_PORT), "--noreload"],
        cwd=product_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    # Khởi động Order Service (Port 8002)
    print("🚀 Đang khởi chạy Order Service trên cổng 8002...")
    o_proc = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", str(ORDER_SERVICE_PORT), "--noreload"],
        cwd=order_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    # Khởi động Report Service (Port 8003)
    print("🚀 Đang khởi chạy Report Service trên cổng 8003...")
    r_proc = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", str(REPORT_SERVICE_PORT), "--noreload"],
        cwd=report_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    try:
        if not wait_for_service(PRODUCT_URL, "Product Service"):
            return False
        if not wait_for_service(ORDER_URL, "Order Service"):
            return False
        if not wait_for_service(REPORT_URL, "Report Service"):
            return False

        print("\n=======================================================")
        print("  BẮT ĐẦU KIỂM THỬ TÍCH HỢP SOA (SERVICE-ORIENTED ARCHITECTURE)")
        print("=======================================================\n")

        # 1. Kiểm tra Dịch vụ Sản phẩm & Số lượng tồn kho ban đầu
        print("1️⃣ [Product Service] Lấy danh sách sản phẩm và kiểm tra tồn kho ban đầu...")
        resp = requests.get(f"{PRODUCT_URL}/api/products/")
        assert resp.status_code == 200, f"Lỗi lấy sản phẩm: {resp.text}"
        products = resp.json()
        assert len(products) >= 3, "Chưa có đủ sản phẩm mẫu"
        p1 = products[0] # iPhone 15 Pro Max
        p2 = products[1] # Dell XPS 15
        p3 = products[2] # Sony WH-1000XM5
        p1_id = p1["id"]
        p1_stock_initial = p1["stock_quantity"]
        p3_id = p3["id"]
        p3_stock_initial = p3["stock_quantity"]
        print(f"  - Sản phẩm 1: '{p1['name']}' (ID: {p1_id}), Tồn kho: {p1_stock_initial}")
        print(f"  - Sản phẩm 3: '{p3['name']}' (ID: {p3_id}), Tồn kho: {p3_stock_initial}")

        # 2. Kiểm tra endpoint check-stock từ Product Service
        print("\n2️⃣ [Product Service] Kiểm tra trực tiếp endpoint check-stock...")
        chk = requests.get(f"{PRODUCT_URL}/api/products/{p1_id}/check-stock/?quantity=2").json()
        assert chk["is_available"] is True
        print(f"  - Yêu cầu 2 sản phẩm: {chk['message']}")

        # 3. Tạo đơn hàng mới từ Order Service (đặt p1: 2 cái, p3: 1 cái)
        print("\n3️⃣ [Order Service] Tạo đơn hàng mới (Order Service tự động gọi Product Service kiểm tra & trừ kho)...")
        order_payload = {
            "customer_name": "Nguyễn Văn An",
            "customer_email": "an.nguyen@example.com",
            "customer_phone": "0912345678",
            "shipping_address": "Số 1 Đại Cồ Việt, Hai Bà Trưng, Hà Nội",
            "notes": "Giao trong giờ hành chính",
            "items": [
                {"product_id": p1_id, "quantity": 2},
                {"product_id": p3_id, "quantity": 1},
            ],
        }
        resp = requests.post(f"{ORDER_URL}/api/orders/", json=order_payload)
        assert resp.status_code == 201, f"Tạo đơn thất bại: {resp.text}"
        order_data = resp.json()
        order_id = order_data["id"]
        print(f"  ✅ Đơn hàng tạo thành công: Mã đơn {order_data['order_code']}, ID: {order_id}")
        print(f"  - Tổng tiền: {float(order_data['total_amount']):,.0f} VNĐ")
        print(f"  - Số mặt hàng trong đơn: {len(order_data['items'])}")

        # 4. Xác minh tồn kho trên Product Service đã được trừ chính xác
        print("\n4️⃣ [Product Service] Xác minh tồn kho sau khi tạo đơn hàng...")
        p1_after = requests.get(f"{PRODUCT_URL}/api/products/{p1_id}/").json()
        p3_after = requests.get(f"{PRODUCT_URL}/api/products/{p3_id}/").json()
        assert p1_after["stock_quantity"] == p1_stock_initial - 2, "Kho p1 chưa trừ đúng"
        assert p3_after["stock_quantity"] == p3_stock_initial - 1, "Kho p3 chưa trừ đúng"
        print(f"  ✅ Tồn kho SP 1: {p1_stock_initial} -> {p1_after['stock_quantity']} (giảm 2)")
        print(f"  ✅ Tồn kho SP 3: {p3_stock_initial} -> {p3_after['stock_quantity']} (giảm 1)")

        # 5. Thử đặt hàng vượt quá số lượng tồn kho (Expect: 400 Bad Request)
        print("\n5️⃣ [Order Service] Thử tạo đơn hàng với số lượng vượt quá tồn kho...")
        fail_payload = {
            "customer_name": "Trần Thị Thử",
            "customer_email": "thu@example.com",
            "customer_phone": "0988888888",
            "shipping_address": "Hà Nội",
            "items": [{"product_id": p2["id"], "quantity": 9999}],
        }
        fail_resp = requests.post(f"{ORDER_URL}/api/orders/", json=fail_payload)
        assert fail_resp.status_code == 400, "Đơn hàng phải bị từ chối"
        print(f"  ✅ Order Service từ chối chính xác: {fail_resp.json()['error']}")

        # 6. Quản lý sản phẩm trong đơn hàng: Thêm sản phẩm mới (Tạo sản phẩm trong đơn)
        print("\n6️⃣ [Order Service] Thêm sản phẩm mới vào đơn hàng (POST /api/orders/<id>/items/)...")
        p4 = products[3] # Logitech Keyboard
        p4_id = p4["id"]
        p4_stock_initial = p4["stock_quantity"]
        add_resp = requests.post(f"{ORDER_URL}/api/orders/{order_id}/items/", json={"product_id": p4_id, "quantity": 2})
        assert add_resp.status_code == 201, f"Lỗi thêm sản phẩm: {add_resp.text}"
        added_item = add_resp.json()["item"]
        added_item_id = added_item["id"]
        print(f"  ✅ Đã thêm: '{added_item['product_name']}' x {added_item['quantity']}")
        print(f"  - Tổng tiền đơn hàng mới: {float(add_resp.json()['order_total']):,.0f} VNĐ")

        # Xác minh kho SP 4 giảm 2
        p4_after_add = requests.get(f"{PRODUCT_URL}/api/products/{p4_id}/").json()
        assert p4_after_add["stock_quantity"] == p4_stock_initial - 2
        print(f"  ✅ Tồn kho SP 4 trên Product Service: {p4_stock_initial} -> {p4_after_add['stock_quantity']} (giảm 2)")

        # 7. Quản lý sản phẩm trong đơn hàng: Xem danh sách sản phẩm (Xem sản phẩm trong đơn)
        print("\n7️⃣ [Order Service] Xem danh sách sản phẩm trong đơn hàng (GET /api/orders/<id>/items/)...")
        items_resp = requests.get(f"{ORDER_URL}/api/orders/{order_id}/items/")
        assert items_resp.status_code == 200
        items_list = items_resp.json()
        print(f"  ✅ Đơn hàng hiện có {len(items_list)} mặt hàng:")
        for it in items_list:
            print(f"     * #{it['id']} {it['product_name']} x {it['quantity']} = {float(it['subtotal']):,.0f} đ")

        # 8. Quản lý sản phẩm trong đơn hàng: Cập nhật số lượng sản phẩm (Cập nhật sản phẩm)
        print("\n8️⃣ [Order Service] Cập nhật số lượng sản phẩm từ 2 lên 3 (PUT /api/orders/<id>/items/<item_id>/)...")
        update_resp = requests.put(
            f"{ORDER_URL}/api/orders/{order_id}/items/{added_item_id}/",
            json={"quantity": 3},
        )
        assert update_resp.status_code == 200, f"Lỗi cập nhật: {update_resp.text}"
        print(f"  ✅ {update_resp.json()['message']}")

        # Xác minh kho SP 4 giảm thêm 1 (tổng giảm 3)
        p4_after_update = requests.get(f"{PRODUCT_URL}/api/products/{p4_id}/").json()
        assert p4_after_update["stock_quantity"] == p4_stock_initial - 3
        print(f"  ✅ Tồn kho SP 4 sau khi tăng thêm 1: {p4_after_update['stock_quantity']}")

        # 9. Quản lý sản phẩm trong đơn hàng: Xóa sản phẩm khỏi đơn (Xóa sản phẩm)
        print("\n9️⃣ [Order Service] Xóa sản phẩm khỏi đơn hàng (DELETE /api/orders/<id>/items/<item_id>/)...")
        del_resp = requests.delete(f"{ORDER_URL}/api/orders/{order_id}/items/{added_item_id}/")
        assert del_resp.status_code == 200, f"Lỗi xóa: {del_resp.text}"
        print(f"  ✅ {del_resp.json()['message']}")

        # Xác minh kho SP 4 đã được hoàn trả lại ban đầu
        p4_after_del = requests.get(f"{PRODUCT_URL}/api/products/{p4_id}/").json()
        assert p4_after_del["stock_quantity"] == p4_stock_initial
        print(f"  ✅ Tồn kho SP 4 đã được hoàn trả nguyên vẹn: {p4_after_del['stock_quantity']}")

        # 10. Cập nhật trạng thái đơn hàng (PENDING -> CONFIRMED -> PROCESSING -> SHIPPED -> DELIVERED)
        print("\n🔟 [Order Service] Cập nhật tiến trình trạng thái đơn hàng (PATCH /api/orders/<id>/status/)...")
        for st in ["CONFIRMED", "PROCESSING", "SHIPPED", "DELIVERED"]:
            st_resp = requests.patch(f"{ORDER_URL}/api/orders/{order_id}/status/", json={"status": st})
            assert st_resp.status_code == 200
            print(f"  ✅ Cập nhật trạng thái thành công -> {st}")

        # 11. Kiểm tra tính năng hoàn kho khi HỦY ĐƠN HÀNG (CANCELLED)
        print("\n1️⃣1️⃣ [Order Service] Tạo đơn hàng mới thứ 2 rồi hủy đơn để kiểm tra tự động hoàn kho...")
        order2_resp = requests.post(f"{ORDER_URL}/api/orders/", json={
            "customer_name": "Phạm Văn Hủy",
            "customer_email": "cancel@example.com",
            "customer_phone": "0999999999",
            "shipping_address": "Đà Nẵng",
            "items": [{"product_id": p1_id, "quantity": 1}],
        })
        order2_id = order2_resp.json()["id"]
        # Kho SP 1 sau khi tạo đơn 2:
        p1_after_o2 = requests.get(f"{PRODUCT_URL}/api/products/{p1_id}/").json()["stock_quantity"]

        # Hủy đơn hàng 2
        cancel_resp = requests.patch(f"{ORDER_URL}/api/orders/{order2_id}/status/", json={"status": "CANCELLED"})
        assert cancel_resp.status_code == 200
        p1_after_cancel = requests.get(f"{PRODUCT_URL}/api/products/{p1_id}/").json()["stock_quantity"]
        assert p1_after_cancel == p1_after_o2 + 1
        print(f"  ✅ Hủy đơn hàng #{order2_id} thành công!")
        print(f"  ✅ Tồn kho SP 1 tự động hoàn lại: {p1_after_o2} -> {p1_after_cancel} (+1)")

        # 12. Kiểm tra Dịch vụ Báo cáo (Report Service - Port 8003)
        print("\n1️⃣2️⃣ [Report Service] Thống kê tồn kho, đã bán, doanh thu, chi phí, lợi nhuận...")
        sum_resp = report_session.get(f"{REPORT_URL}/api/reports/summary/")
        assert sum_resp.status_code == 200, f"Lỗi summary report: {sum_resp.text}"
        summary = sum_resp.json()
        assert float(summary["total_revenue"]) > 0
        assert float(summary["total_cost"]) > 0
        assert float(summary["total_profit"]) == float(summary["total_revenue"]) - float(summary["total_cost"])
        print(
            f"  ✅ Báo cáo tổng hợp: Tồn kho={summary['total_stock_quantity']}, "
            f"Đã bán={summary['total_sold_quantity']}, "
            f"Doanh thu={float(summary['total_revenue']):,.0f} đ, "
            f"Chi phí={float(summary['total_cost']):,.0f} đ, "
            f"Lợi nhuận={float(summary['total_profit']):,.0f} đ"
        )

        prod_rep = report_session.get(f"{REPORT_URL}/api/reports/products/")
        assert prod_rep.status_code == 200
        print(f"  ✅ Báo cáo theo sản phẩm: {len(prod_rep.json()['products'])} sản phẩm")

        ord_rep = report_session.get(f"{REPORT_URL}/api/reports/orders/")
        assert ord_rep.status_code == 200
        print(f"  ✅ Báo cáo theo đơn hàng: {len(ord_rep.json()['orders'])} đơn hàng hợp lệ")

        snap_resp = report_session.post(
            f"{REPORT_URL}/api/reports/snapshots/generate/",
            json={"report_type": "SUMMARY"},
        )
        assert snap_resp.status_code == 201, f"Lỗi lưu snapshot: {snap_resp.text}"
        print(f"  ✅ Đã lưu bản chụp báo cáo vào report_db.sqlite3: {snap_resp.json()['report_code']}")

        print("\n=======================================================")
        print("🎉 TẤT CẢ CÁC BƯỚC KIỂM THỬ TÍCH HỢP SOA ĐÃ VƯỢT QUA 100%!")
        print("=======================================================\n")
        return True

    finally:
        print("🛑 Đang dừng các service...")
        p_proc.terminate()
        o_proc.terminate()
        r_proc.terminate()
        try:
            p_proc.wait(timeout=3)
            o_proc.wait(timeout=3)
            r_proc.wait(timeout=3)
        except Exception:
            p_proc.kill()
            o_proc.kill()
            r_proc.kill()
        print("✅ Đã giải phóng cổng 8001, 8002 và 8003.")

if __name__ == "__main__":
    success = run_integration_test()
    sys.exit(0 if success else 1)
