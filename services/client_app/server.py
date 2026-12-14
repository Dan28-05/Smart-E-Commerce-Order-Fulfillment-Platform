"""
Web Client độc lập cho Quy trình Bán hàng SOA (Port 8000).
Phục vụ giao diện HTML/CSS/JS kết nối trực tiếp tới:
  - Product Service: http://localhost:8001 (Swagger: /swagger/)
  - Order Service:   http://localhost:8002 (Swagger: /swagger/)
  - Report Service:  http://localhost:8003 (Swagger: /swagger/)

Chạy:
  python services/client_app/server.py
  python services/client_app/server.py --port 8000
"""
import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class NoCacheStaticHandler(SimpleHTTPRequestHandler):
    """Phục vụ file tĩnh không cache để dễ phát triển và kiểm thử."""

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        super().end_headers()

    def log_message(self, format, *args):  # noqa: A002
        print(f"[Client UI] {self.address_string()} - {format % args}")


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    static_dir = str(Path(__file__).resolve().parent)
    handler = functools.partial(NoCacheStaticHandler, directory=static_dir)
    httpd = ThreadingHTTPServer((host, port), handler)

    print("=" * 72)
    print("  SOA SALES WORKFLOW CLIENT - GIAO DIỆN HỆ THỐNG BÁN HÀNG")
    print("=" * 72)
    print(f"  Client UI:       http://localhost:{port}/")
    print("  Product Service: http://localhost:8001/  (Swagger: http://localhost:8001/swagger/)")
    print("  Order Service:   http://localhost:8002/  (Swagger: http://localhost:8002/swagger/)")
    print("  Report Service:  http://localhost:8003/  (Swagger: http://localhost:8003/swagger/)")
    print("=" * 72)
    print("  Nhấn Ctrl+C để dừng Client server.\n")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng SOA Sales Workflow Client.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy Web Client độc lập cho hệ thống bán hàng SOA.")
    parser.add_argument("--host", default="127.0.0.1", help="Host lắng nghe (mặc định: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Cổng lắng nghe (mặc định: 8000)")
    args = parser.parse_args()
    run_server(host=args.host, port=args.port)
