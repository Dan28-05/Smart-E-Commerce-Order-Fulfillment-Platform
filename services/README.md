# Kiến Trúc Dịch Vụ Quản Lý Đơn Hàng & Sản Phẩm (SOA Architecture)

Hệ thống được thiết kế và triển khai tuân thủ nghiêm ngặt theo **Kiến trúc hướng dịch vụ (Service-Oriented Architecture - SOA)**:
- **Tính tự chủ (Autonomy)**: Mỗi dịch vụ là một ứng dụng độc lập, có mã nguồn, vòng đời và cấu hình riêng.
- **Tách biệt cổng mạng (Port Isolation)**: Mỗi dịch vụ hoạt động độc lập trên một cổng mạng riêng.
- **Cơ sở dữ liệu độc lập (Database-per-service)**: Mỗi dịch vụ sở hữu cơ sở dữ liệu riêng biệt, không dùng chung database và không join bảng chéo.
- **Giao tiếp qua giao thức mạng chuẩn (Loose Coupling & Network API)**: Giao tiếp hoàn toàn thông qua REST API (HTTP JSON) qua mạng.

---

## 1. Tổng quan Kiến Trúc và Các Dịch Vụ

| Dịch vụ | Cổng mạng (Port) | Cơ sở dữ liệu | Swagger UI | Vai trò chính |
| :--- | :---: | :--- | :--- | :--- |
| **Web Client (SOA Sales Portal)** | `8000` | *(Stateless UI)* | — | Giao diện mua hàng, giỏ hàng, thanh toán/vận chuyển, lập báo cáo, biểu đồ thống kê & Nhật ký API trực tiếp (`services/client_app/`). |
| **Product Service** (Dịch vụ Quản lý Sản phẩm) | `8001` | `product_service/product_db.sqlite3` | `http://localhost:8001/swagger/` | Quản lý danh mục sản phẩm, giá bán, giá vốn, số lượng tồn kho (`GET /products`, `PUT /products/:id` và `/api/products/`). |
| **Order Service** (Dịch vụ Quản lý Đơn hàng) | `8002` | `order_service/order_db.sqlite3` | `http://localhost:8002/swagger/` | Quản lý đơn hàng và sản phẩm trong đơn (`POST /orders`, `POST /order_items`, `PUT /orders/:id` với `status: "completed"` và `/api/orders/`). |
| **Report Service** (Dịch vụ Báo cáo Thống kê) | `8003` | `report_service/report_db.sqlite3` | `http://localhost:8003/swagger/` | Tạo và thống kê báo cáo đơn hàng & sản phẩm (`POST/GET /reports/orders`, `/reports/orders/:id`, `POST/GET /reports/products`, `/reports/products/:id`). |

---

## 1.5. Quy trình Bán hàng Chuẩn (Sales Workflow APIs)

Web Client mặc định gửi thông tin khách hàng và danh sách `{product_id, quantity}` trong một yêu cầu `POST /api/orders/`. Order Service lấy giá từ Product Service, trừ kho và lưu đơn trong giao dịch CSDL. Nếu tạo đơn lỗi, Order Service hoàn lại các lần trừ kho đã được Product Service xác nhận. Nếu Product Service báo lỗi khi hoàn kho, API trả `503` cùng danh sách sản phẩm chưa hoàn.

Chọn **Demo bài 6 (gọi từng API)** ở giỏ hàng để chạy quy trình dưới đây từ Web Client.

Hệ thống hỗ trợ đầy đủ 5 bước quy trình bán hàng qua Postman, Swagger UI hoặc trực tiếp trên Web Client (`http://localhost:8000/`):

1. **Chọn sản phẩm**: `GET http://localhost:8001/products`
2. **Tạo đơn hàng & Cập nhật kho**:
   - `POST http://localhost:8002/orders` — `{"customer_name": "...", "customer_email": "..."}`
   - `POST http://localhost:8002/order_items` — `{"order_id": 1, "items": [{"product_id": 1, "quantity": 2, "unit_price": 29990000}]}` (hỗ trợ cả single object)
   - `PUT http://localhost:8001/products/:id` — `{"stock_quantity": <số_lượng_còn_lại>}`
3. **Cập nhật trạng thái sau thanh toán & vận chuyển**:
   - `PUT http://localhost:8002/orders/:id` — `{"status": "completed"}`
4. **Tạo báo cáo đơn hàng và sản phẩm**:
   - `POST http://localhost:8003/reports/orders` — `{"order_id": 1}`. Report Service lấy chi tiết đơn và tính doanh thu, giá vốn, lợi nhuận từ các dòng hàng đã lưu.
   - `POST http://localhost:8003/reports/products` — `{"order_id": 1}`. Report Service lấy dòng hàng từ Order Service và thông tin sản phẩm, tồn kho từ Product Service.
   - Có thể tiếp tục gửi danh sách `{product_id, total_sold, revenue, cost}` cho luồng nhập báo cáo của bài 6. Khi có `order_id`, số liệu lấy theo dữ liệu đã lưu ở Order Service.
5. **Thống kê bán hàng**:
   - `GET http://localhost:8003/reports/orders` & `GET http://localhost:8003/reports/orders/:id`
   - `GET http://localhost:8003/reports/products` & `GET http://localhost:8003/reports/products/:id`

### Xác thực và xóa báo cáo (bài 5)

- Chạy ứng dụng xác thực bài 2 trên cổng `8004` (ví dụ `python manage.py runserver 127.0.0.1:8004` sau khi cấu hình CSDL và thiết lập Django của ứng dụng). Nếu dùng địa chỉ khác, đặt `AUTH_SERVICE_USER_URL` cho Report Service thành URL đầy đủ của `/api/users/me/`.
- Đăng nhập bằng `POST /api/auth/login/` của bài 2 và dùng giá trị `access` trong header `Authorization: Bearer <access>` khi gọi API báo cáo. Web Client nhận token qua **Cấu hình cổng dịch vụ** và giữ token trong bộ nhớ của trang. Swagger nhận token qua **Authorize**.
- `DELETE /reports/orders/:id` dùng ID bản ghi báo cáo đơn hàng. `DELETE /reports/products/:id` dùng ID sản phẩm trong báo cáo. Xóa thành công trả `204`. Báo cáo không tồn tại trả `404`.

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

Chạy dịch vụ xác thực bài 2 và đặt biến môi trường `REPORT_ACCESS_TOKEN` bằng access token của tài khoản kiểm thử. Hai script tích hợp tự khởi động Product, Order và Report Service. Chạy trên CSDL thử vì script tạo đơn và báo cáo.

Kiểm thử riêng các API báo cáo với CSDL thử tự động của Django:
```bash
python services/report_service/manage.py test reports
```
Kiểm thử toàn bộ quy trình bán hàng mới (5 bước + Swagger UI + CORS):
```bash
python services/test_sales_workflow.py
```

Kiểm thử tương thích ngược toàn bộ API `/api/...` cũ:
```bash
python services/test_soa_integration.py
```

### Bước 3: Khởi chạy hệ thống & Web Client
Chạy nhanh cả 3 service + Web Client (`http://localhost:8000/`) bằng script:
- Windows PowerShell: `./services/run_services.ps1`
- Windows CMD: `services\run_services.bat`

Hoặc mở 4 terminal riêng biệt:

**Terminal 1 (Product Service - 8001):**
```bash
cd services/product_service
python manage.py runserver 8001
```

**Terminal 2 (Order Service - 8002):**
```bash
cd services/order_service
python manage.py runserver 8002
```

**Terminal 3 (Report Service - 8003):**
```bash
cd services/report_service
python manage.py runserver 8003
```

**Terminal 4 (Sales Workflow Web Client - 8000):**
```bash
python services/client_app/server.py --port 8000
```
