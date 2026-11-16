# PowerShell Script chạy cả 2 dịch vụ độc lập theo kiến trúc SOA
# Product Service (Port 8001, product_db.sqlite3)
# Order Service   (Port 8002, order_db.sqlite3)

$BaseDir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  KHỞI CHẠY HỆ THỐNG SOA: PRODUCT SERVICE & ORDER SERVICE  " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Khởi chạy Product Service
Write-Host "`n[1/2] Đang khởi chạy Product Service trên cổng 8001..." -ForegroundColor Green
Start-Process -FilePath "python" -ArgumentList "services\product_service\manage.py runserver 8001" -WorkingDirectory (Split-Path -Parent $BaseDir)

# 2. Khởi chạy Order Service
Write-Host "[2/2] Đang khởi chạy Order Service trên cổng 8002..." -ForegroundColor Green
Start-Process -FilePath "python" -ArgumentList "services\order_service\manage.py runserver 8002" -WorkingDirectory (Split-Path -Parent $BaseDir)

Write-Host "`n✅ Cả 2 dịch vụ đã được khởi chạy trong cửa sổ riêng biệt!" -ForegroundColor Yellow
Write-Host "  - Product Service: http://127.0.0.1:8001/" -ForegroundColor White
Write-Host "  - Order Service:   http://127.0.0.1:8002/" -ForegroundColor White
Write-Host "`nĐể chạy kiểm thử tự động toàn diện: python services\test_soa_integration.py" -ForegroundColor Cyan
