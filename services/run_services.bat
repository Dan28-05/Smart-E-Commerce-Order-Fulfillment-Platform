@echo off
echo ========================================================================
echo   KHOI CHAY HE THONG SOA: PRODUCT, ORDER ^& REPORT SERVICES
echo ========================================================================

start "Product Service (Port 8001)" cmd /k "cd /d %~dp0product_service && python manage.py runserver 8001"
start "Order Service (Port 8002)" cmd /k "cd /d %~dp0order_service && python manage.py runserver 8002"
start "Report Service (Port 8003)" cmd /k "cd /d %~dp0report_service && python manage.py runserver 8003"

echo Dang khoi chay Product Service (8001), Order Service (8002) va Report Service (8003)...
echo Kiem tra tai:
echo   - Product Service: http://127.0.0.1:8001/
echo   - Order Service:   http://127.0.0.1:8002/
echo   - Report Service:  http://127.0.0.1:8003/
pause
