# Kiến Trúc Dịch Vụ Quản Lý Đơn Hàng & Sản Phẩm (SOA Architecture)

Hệ thống được thiết kế và triển khai tuân thủ nghiêm ngặt theo **Kiến trúc hướng dịch vụ (Service-Oriented Architecture - SOA)**:
- **Tính tự chủ (Autonomy)**: Mỗi dịch vụ là một ứng dụng độc lập, có mã nguồn, vòng đời và cấu hình riêng.
- **Tách biệt cổng mạng (Port Isolation)**: Mỗi dịch vụ hoạt động độc lập trên một cổng mạng riêng.
- **Cơ sở dữ liệu độc lập (Database-per-service)**: Mỗi dịch vụ sở hữu cơ sở dữ liệu riêng biệt, không dùng chung database và không join bảng chéo.
- **Giao tiếp qua giao thức mạng chuẩn (Loose Coupling & Network API)**: Giao tiếp hoàn toàn thông qua REST API (HTTP JSON) qua mạng.

---

## 1. Tổng quan Kiến Trúc và Các Dịch Vụ

| Dịch vụ | Cổng mạng (Port) | Cơ sở dữ liệu | Vai trò chính |
| :--- | :---: | :--- | :--- |
| **Product Service** (Dịch vụ Quản lý Sản phẩm) | `8001` | `product_service/product_db.sqlite3` | Quản lý danh mục sản phẩm, giá bán, giá vốn, số lượng tồn kho; cung cấp API kiểm tra tồn kho, trừ tồn kho và hoàn kho. |
| **Order Service** (Dịch vụ Quản lý Đơn hàng) | `8002` | `order_service/order_db.sqlite3` | Quản lý đơn hàng và các mặt hàng trong đơn; tự động gọi Product Service qua HTTP để kiểm tra tồn kho trước khi đặt/sửa/xóa sản phẩm, cập nhật trạng thái đơn hàng. |
| **Report Service** (Dịch vụ Báo cáo Thống kê) | `8003` | `report_service/report_db.sqlite3` | Tổng hợp thống kê số lượng hàng tồn, hàng bán được, doanh thu, chi phí, lợi nhuận (báo cáo theo sản phẩm & theo đơn hàng) và lưu lịch sử bản chụp báo cáo. |

---

## 2. Chi tiết Chức Năng Dịch Vụ Quản Lý Đơn Hàng (Order Service)

### 2.1. Quản lý Đơn hàng (Orders)
1. **Tạo đơn hàng mới (`POST /api/orders/`)**:
   - Nhận thông tin người nhận, địa chỉ và danh sách sản phẩm cần đặt.
   - Gọi Product Service để **kiểm tra số lượng tồn kho** của từng sản phẩm.
   - Nếu không đủ hàng: Trả về lỗi `400 Bad Request` kèm thông báo chi tiết tồn kho hiện tại.
   - Nếu đủ hàng: Trừ kho trên Product Service và tạo đơn hàng cùng các sản phẩm trong đơn, tự động tính tổng tiền.
2. **Xem danh sách và chi tiết đơn hàng (`GET /api/orders/`, `GET /api/orders/<id>/`)**:
   - Hiển thị đầy đủ thông tin đơn hàng, danh sách sản phẩm, giá tiền và trạng thái.
   - Hỗ trợ lọc theo trạng thái (`?status=PENDING`) và tìm kiếm theo mã đơn / tên khách hàng.
3. **Cập nhật trạng thái đơn hàng (`PATCH /api/orders/<id>/status/`)**:
   - Chuyển tiếp trạng thái: `PENDING` -> `CONFIRMED` -> `PROCESSING` -> `SHIPPED` -> `DELIVERED`.
   - Khi chuyển sang trạng thái `CANCELLED` (Hủy đơn): **Tự động gọi Product Service để hoàn trả lại số lượng tồn kho** cho tất cả các sản phẩm có trong đơn hàng.
4. **Xóa đơn hàng (`DELETE /api/orders/<id>/`)**:
   - Xóa đơn hàng và tự động hoàn trả tồn kho nếu đơn hàng chưa hủy trước đó.

### 2.2. Quản lý Sản phẩm trong Đơn hàng (Order Items CRUD)
1. **Tạo / Thêm sản phẩm vào đơn hàng (`POST /api/orders/<id>/items/`)**:
   - Kiểm tra số lượng tồn kho từ Product Service.
   - Nếu đủ, trừ tồn kho trên Product Service và thêm sản phẩm vào đơn hàng (hoặc cộng dồn số lượng nếu đã có).
   - Tự động tính lại tổng tiền đơn hàng.
2. **Xem danh sách sản phẩm trong đơn hàng (`GET /api/orders/<id>/items/`)**:
   - Liệt kê toàn bộ các sản phẩm trong đơn hàng, đơn giá, số lượng và thành tiền.
3. **Xem chi tiết một sản phẩm trong đơn hàng (`GET /api/orders/<id>/items/<item_id>/`)**.
4. **Cập nhật sản phẩm trong đơn hàng (`PUT/PATCH /api/orders/<id>/items/<item_id>/`)**:
   - Cho phép thay đổi số lượng mua.
   - Nếu số lượng tăng $\Delta$: Kiểm tra và trừ thêm tồn kho $\Delta$ trên Product Service.
   - Nếu số lượng giảm $\Delta$: Hoàn trả tồn kho $\Delta$ về Product Service.
   - Tự động tính lại thành tiền và tổng đơn hàng.
5. **Xóa sản phẩm khỏi đơn hàng (`DELETE /api/orders/<id>/items/<item_id>/`)**:
   - Hoàn trả lại số lượng tồn kho của sản phẩm đó về Product Service.
   - Xóa sản phẩm khỏi đơn hàng và tính lại tổng tiền đơn hàng.

---

## 3. Danh mục API Endpoints

### 📦 Product Service (Port 8001)
- `GET /api/products/`: Danh sách sản phẩm (có query lọc `?active=true`)
- `POST /api/products/`: Thêm sản phẩm mới
- `GET /api/products/<id>/`: Xem chi tiết sản phẩm
- `PUT/PATCH /api/products/<id>/`: Cập nhật thông tin sản phẩm
- `DELETE /api/products/<id>/`: Xóa sản phẩm
- `GET /api/products/<id>/check-stock/?quantity=X`: **Kiểm tra tồn kho cho số lượng X**
- `POST /api/products/<id>/reduce-stock/`: Trừ số lượng tồn kho `{"quantity": X}`
- `POST /api/products/<id>/restore-stock/`: Hoàn trả số lượng tồn kho `{"quantity": X}`

### 🛒 Order Service (Port 8002)
- `GET /api/orders/`: Danh sách đơn hàng (`?status=PENDING`, `?q=keyword`)
- `POST /api/orders/`: Tạo đơn hàng mới
- `GET /api/orders/<id>/`: Xem chi tiết đơn hàng
- `PUT/PATCH /api/orders/<id>/`: Sửa thông tin người nhận, địa chỉ, ghi chú
- `DELETE /api/orders/<id>/`: Xóa đơn hàng (tự động hoàn kho)
- `PATCH /api/orders/<id>/status/`: Cập nhật trạng thái đơn hàng (`PENDING`, `CONFIRMED`, `PROCESSING`, `SHIPPED`, `DELIVERED`, `CANCELLED`)
- `GET /api/orders/<id>/items/`: Xem danh sách sản phẩm trong đơn
- `POST /api/orders/<id>/items/`: Thêm sản phẩm vào đơn (kiểm tra tồn kho & trừ kho)
- `GET /api/orders/<id>/items/<item_id>/`: Xem chi tiết sản phẩm trong đơn
- `PUT/PATCH /api/orders/<id>/items/<item_id>/`: Cập nhật số lượng sản phẩm (điều chỉnh tồn kho)
- `DELETE /api/orders/<id>/items/<item_id>/`: Xóa sản phẩm khỏi đơn (hoàn kho)

### 📊 Report Service (Port 8003)
- `GET /api/reports/summary/`: Báo cáo tổng hợp (số lượng hàng tồn, hàng bán được, doanh thu, chi phí, lợi nhuận, tỷ suất lợi nhuận)
- `GET /api/reports/products/`: Báo cáo chi tiết theo từng sản phẩm (hỗ trợ `?product_id=X`, `?status=DELIVERED`)
- `GET /api/reports/orders/`: Báo cáo chi tiết theo từng đơn hàng (hỗ trợ `?order_id=X`, `?status=DELIVERED`)
- `GET /api/reports/snapshots/`: Xem danh sách các bản chụp báo cáo đã lưu trong `report_db.sqlite3`
- `POST /api/reports/snapshots/generate/`: Tạo và lưu bản chụp báo cáo (`{"report_type": "SUMMARY" | "BY_PRODUCT" | "BY_ORDER"}`)
- `GET/DELETE /api/reports/snapshots/<id>/`: Xem chi tiết hoặc xóa bản lưu báo cáo

---

## 4. Hướng dẫn Khởi Chạy & Kiểm Thử

### Bước 1: Khởi tạo dữ liệu mẫu
```bash
python services/seed_data.py
```

### Bước 2: Chạy kiểm thử tích hợp tự động (End-to-End SOA Test)
Script sẽ tự động khởi chạy cả 3 server trên cổng 8001, 8002 và 8003, gửi các HTTP request thực tế qua mạng để kiểm chứng toàn bộ luồng tích hợp:
```bash
python services/test_soa_integration.py
```

### Bước 3: Khởi chạy thủ công các service
Mở 3 cửa sổ terminal riêng biệt:

**Terminal 1 (Product Service):**
```bash
cd services/product_service
python manage.py runserver 8001
```

**Terminal 2 (Order Service):**
```bash
cd services/order_service
python manage.py runserver 8002
```

**Terminal 3 (Report Service):**
```bash
cd services/report_service
python manage.py runserver 8003
```

Hoặc chạy nhanh bằng file script có sẵn:
- Windows PowerShell: `./services/run_services.ps1`
- Windows CMD: `services\run_services.bat`
