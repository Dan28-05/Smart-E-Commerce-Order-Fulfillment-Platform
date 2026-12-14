@echo off
echo ========================================================================
echo   KHOI CHAY HE THONG BAN HANG SOA + WEB CLIENT (8000 / 8001 / 8002 / 8003)
echo ========================================================================

start "Product Service (Port 8001)" cmd /k "cd /d %~dp0product_service && python manage.py runserver 8001"
start "Order Service (Port 8002)" cmd /k "cd /d %~dp0order_service && python manage.py runserver 8002"
start "Report Service (Port 8003)" cmd /k "cd /d %~dp0report_service && python manage.py runserver 8003"
start "Sales Web Client (Port 8000)" cmd /k "cd /d %~dp0client_app && python server.py --port 8000"

echo Dang khoi chay 3 dich vu SOA va Web Client...
echo Kiem tra tai:
echo   - Web Client UI:   http://localhost:8000/
echo   - Product Service: http://localhost:8001/  (Swagger: http://localhost:8001/swagger/)
echo   - Order Service:   http://localhost:8002/  (Swagger: http://localhost:8002/swagger/)
echo   - Report Service:  http://localhost:8003/  (Swagger: http://localhost:8003/swagger/)
pause
