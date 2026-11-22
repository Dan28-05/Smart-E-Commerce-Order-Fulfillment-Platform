# PowerShell Script chạy cả 3 dịch vụ độc lập theo kiến trúc SOA
# Product Service (Port 8001, product_db.sqlite3)
# Order Service   (Port 8002, order_db.sqlite3)
# Report Service  (Port 8003, report_db.sqlite3)

$BaseDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "========================================================================" -ForegroundColor Cyan
Write-Host "  KHỞI CHẠY HỆ THỐNG SOA: PRODUCT, ORDER & REPORT SERVICES              " -ForegroundColor Cyan
Write-Host "========================================================================" -ForegroundColor Cyan

# 1. Khởi chạy Product Service
Write-Host "`n[1/3] Đang khởi chạy Product Service trên cổng 8001..." -ForegroundColor Green
Start-Process -FilePath "python" -ArgumentList "services\product_service\manage.py runserver 8001" -WorkingDirectory (Split-Path -Parent $BaseDir)

# 2. Khởi chạy Order Service
Write-Host "[2/3] Đang khởi chạy Order Service trên cổng 8002..." -ForegroundColor Green
Start-Process -FilePath "python" -ArgumentList "services\order_service\manage.py runserver 8002" -WorkingDirectory (Split-Path -Parent $BaseDir)

# 3. Khởi chạy Report Service
Write-Host "[3/3] Đang khởi chạy Report Service trên cổng 8003..." -ForegroundColor Green
Start-Process -FilePath "python" -ArgumentList "services\report_service\manage.py runserver 8003" -WorkingDirectory (Split-Path -Parent $BaseDir)

Write-Host "`n✅ Cả 3 dịch vụ đã được khởi chạy trong cửa sổ riêng biệt!" -ForegroundColor Yellow
Write-Host "  - Product Service: http://127.0.0.1:8001/" -ForegroundColor White
Write-Host "  - Order Service:   http://127.0.0.1:8002/" -ForegroundColor White
Write-Host "  - Report Service:  http://127.0.0.1:8003/" -ForegroundColor White
Write-Host "`nĐể chạy kiểm thử tự động toàn diện: python services\test_soa_integration.py" -ForegroundColor Cyan
