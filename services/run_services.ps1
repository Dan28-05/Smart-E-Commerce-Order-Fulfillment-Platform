# PowerShell Script chạy toàn bộ hệ thống SOA + Web Client độc lập
# Client UI       (Port 8000, Web Client)
# Product Service (Port 8001, product_db.sqlite3, Swagger: /swagger/)
# Order Service   (Port 8002, order_db.sqlite3,   Swagger: /swagger/)
# Report Service  (Port 8003, report_db.sqlite3,  Swagger: /swagger/)

$BaseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $BaseDir

Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host "  KHỞI CHẠY HỆ THỐNG BÁN HÀNG SOA + WEB CLIENT (8000 / 8001 / 8002 / 8003)" -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan

# 1. Khởi chạy Product Service
Write-Host "`n[1/4] Đang khởi chạy Product Service trên cổng 8001..." -ForegroundColor Green
Start-Process -FilePath "python" -ArgumentList "services\product_service\manage.py runserver 8001" -WorkingDirectory $ProjectRoot

# 2. Khởi chạy Order Service
Write-Host "[2/4] Đang khởi chạy Order Service trên cổng 8002..." -ForegroundColor Green
Start-Process -FilePath "python" -ArgumentList "services\order_service\manage.py runserver 8002" -WorkingDirectory $ProjectRoot

# 3. Khởi chạy Report Service
Write-Host "[3/4] Đang khởi chạy Report Service trên cổng 8003..." -ForegroundColor Green
Start-Process -FilePath "python" -ArgumentList "services\report_service\manage.py runserver 8003" -WorkingDirectory $ProjectRoot

# 4. Khởi chạy Web Client (Port 8000)
Write-Host "[4/4] Đang khởi chạy Sales Workflow Web Client trên cổng 8000..." -ForegroundColor Green
Start-Process -FilePath "python" -ArgumentList "services\client_app\server.py --port 8000" -WorkingDirectory $ProjectRoot

Write-Host "`n✅ Toàn bộ hệ thống đã được khởi chạy!" -ForegroundColor Yellow
Write-Host "  - Web Client (UI):  http://localhost:8000/" -ForegroundColor Cyan
Write-Host "  - Product Service:  http://localhost:8001/   (Swagger: http://localhost:8001/swagger/)" -ForegroundColor White
Write-Host "  - Order Service:    http://localhost:8002/   (Swagger: http://localhost:8002/swagger/)" -ForegroundColor White
Write-Host "  - Report Service:   http://localhost:8003/   (Swagger: http://localhost:8003/swagger/)" -ForegroundColor White
Write-Host "`nKiểm thử tự động quy trình bán hàng: python services\test_sales_workflow.py" -ForegroundColor Cyan
Write-Host "Kiểm thử tích hợp SOA cũ:            python services\test_soa_integration.py" -ForegroundColor Cyan
