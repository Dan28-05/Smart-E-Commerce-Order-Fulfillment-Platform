from decimal import Decimal
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from reports.client import ExternalServiceError, OrderServiceClient, ProductServiceClient
from reports.models import OrderReport, ProductReport, ReportSnapshot, ReportType
from reports.serializers import (
    GenerateSnapshotInputSerializer,
    OrderReportCreateSerializer,
    OrderReportSerializer,
    OrderReportSourceSerializer,
    ProductReportCreateSerializer,
    ProductReportSerializer,
    ReportItemInputSerializer,
    ReportSnapshotSerializer,
)
from reports.services import (
    build_order_report,
    build_product_report,
    build_summary_report,
    save_report_snapshot,
)


def _load_report_input(request_data, serializer_cls):
    if not isinstance(request_data, dict) or request_data.get("order_id") is None:
        return _extract_report_items(request_data, serializer_cls)

    selector = OrderReportSourceSerializer(data=request_data)
    selector.is_valid(raise_exception=True)
    order_id = selector.validated_data["order_id"]
    try:
        order = OrderServiceClient().get_order(order_id)
    except ExternalServiceError as exc:
        return None, None, Response({"error": exc.message}, status=exc.status_code)

    if not order["items"]:
        raise ValidationError({"order_id": "Đơn hàng chưa có sản phẩm."})
    items = [
        {
            "product_id": item["product_id"],
            "product_name": item["product_name"],
            "total_sold": item["quantity"],
            "revenue": Decimal(item["unit_price"]) * item["quantity"],
            "cost": Decimal(item["unit_cost"]) * item["quantity"],
        }
        for item in order["items"]
    ]
    return {
        "order_id": order_id,
        "order_code": order["order_code"],
        "customer_name": order["customer_name"],
        "customer_email": order["customer_email"],
        "status": order["status"],
    }, items, None


def _should_save(request) -> bool:
    return request.query_params.get("save", "").lower() in ("true", "1", "yes")


def _calc_margin(revenue: Decimal, profit: Decimal) -> Decimal:
    if revenue > Decimal("0.00"):
        return round((profit / revenue) * Decimal("100"), 2)
    return Decimal("0.00")


def _fetch_product_map_soft() -> dict:
    """Truy vấn thông tin sản phẩm từ Product Service (soft fallback nếu Product Service offline)."""
    try:
        products = ProductServiceClient(timeout=2).list_products()
        return {p["id"]: p for p in products}
    except Exception:
        return {}


def _extract_report_items(request_data, serializer_cls):
    """
    Hỗ trợ 3 định dạng đầu vào cho POST /reports/orders và POST /reports/products:
    1) Raw JSON array: [{product_id, total_sold, revenue, cost}, ...]
    2) Object có danh sách `items`: {..., "items": [{product_id, total_sold, revenue, cost}, ...]}
    3) Object 1 phần tử phẳng: {..., "product_id": 1, "total_sold": 2, "revenue": ..., "cost": ...}
    """
    if isinstance(request_data, list):
        if not request_data:
            return None, None, Response(
                {"error": "Danh sách dữ liệu báo cáo không được rỗng."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        item_ser = ReportItemInputSerializer(data=request_data, many=True)
        item_ser.is_valid(raise_exception=True)
        return {}, list(item_ser.validated_data), None

    ser = serializer_cls(data=request_data)
    ser.is_valid(raise_exception=True)
    validated = ser.validated_data
    if validated.get("items") is not None:
        items = list(validated["items"])
    else:
        items = [
            {
                "product_id": validated["product_id"],
                "total_sold": validated["total_sold"],
                "revenue": validated["revenue"],
                "cost": validated["cost"],
                "product_name": validated.get("product_name", ""),
                "sku": validated.get("sku", ""),
            }
        ]
    return validated, items, None


class WorkflowOrderReportListCreateView(APIView):
    """
    API Báo cáo Đơn hàng theo quy trình bán hàng:
    - GET /reports/orders: Thống kê toàn bộ báo cáo đơn hàng đã lập trong report_db.sqlite3.
    - POST /reports/orders: Tạo báo cáo đơn hàng mới từ danh sách {product_id, total_sold, revenue, cost}.
    """

    @extend_schema(
        operation_id="reports_orders_list",
        summary="Thống kê danh sách báo cáo đơn hàng (GET /reports/orders)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        queryset = OrderReport.objects.all()
        order_id_param = request.query_params.get("order_id")
        if order_id_param:
            try:
                queryset = queryset.filter(order_id=int(order_id_param))
            except ValueError:
                return Response(
                    {"error": "Tham số order_id phải là số nguyên."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        reports = list(queryset)
        total_sold = sum(r.total_sold for r in reports)
        total_revenue = sum((r.revenue for r in reports), Decimal("0.00"))
        total_cost = sum((r.cost for r in reports), Decimal("0.00"))
        total_profit = total_revenue - total_cost
        margin = _calc_margin(total_revenue, total_profit)

        return Response(
            {
                "count": len(reports),
                "summary": {
                    "order_count": len(reports),
                    "total_sold": total_sold,
                    "total_revenue": str(total_revenue),
                    "total_cost": str(total_cost),
                    "total_profit": str(total_profit),
                    "profit_margin_percent": str(margin),
                },
                "reports": OrderReportSerializer(reports, many=True).data,
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        summary="Tạo báo cáo đơn hàng (POST /reports/orders)",
        description=(
            "Nhận danh sách {product_id, total_sold, revenue, cost} (có thể truyền mảng trực tiếp "
            "hoặc bọc trong object cùng order_id, order_code, customer_name, customer_email) "
            "để tính toán doanh thu, chi phí, lợi nhuận và lưu vào report_db.sqlite3."
        ),
        request=OrderReportCreateSerializer,
        responses={201: OrderReportSerializer},
        examples=[
            OpenApiExample(
                "Tạo báo cáo đơn hàng kèm thông tin đơn",
                value={
                    "order_id": 1,
                    "order_code": "ORD-20261214-ABC123",
                    "customer_name": "Nguyễn Văn An",
                    "customer_email": "an.nguyen@example.com",
                    "status": "COMPLETED",
                    "items": [
                        {
                            "product_id": 1,
                            "total_sold": 2,
                            "revenue": 59980000,
                            "cost": 49000000,
                        }
                    ],
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request):
        meta, raw_items, err_resp = _load_report_input(request.data, OrderReportCreateSerializer)
        if err_resp is not None:
            return err_resp

        order_id = meta.get("order_id")
        if order_id is not None:
            existing = OrderReport.objects.filter(order_id=order_id).first()
            if existing:
                return Response(
                    {
                        "error": f"Đơn hàng #{order_id} đã được lập báo cáo trước đó ({existing.report_code}).",
                        "existing_report": OrderReportSerializer(existing).data,
                    },
                    status=status.HTTP_409_CONFLICT,
                )

        product_map = _fetch_product_map_soft()
        normalized_items = []
        total_sold = 0
        total_revenue = Decimal("0.00")
        total_cost = Decimal("0.00")

        for entry in raw_items:
            pid = entry["product_id"]
            qty = int(entry["total_sold"])
            rev = Decimal(str(entry["revenue"]))
            cost = Decimal(str(entry["cost"]))
            profit = rev - cost
            p_info = product_map.get(pid, {})
            p_name = (entry.get("product_name") or "").strip() or p_info.get("name") or f"Sản phẩm #{pid}"
            sku = (entry.get("sku") or "").strip() or p_info.get("sku") or ""

            total_sold += qty
            total_revenue += rev
            total_cost += cost
            normalized_items.append({
                "product_id": pid,
                "product_name": p_name,
                "sku": sku,
                "total_sold": qty,
                "revenue": str(rev),
                "cost": str(cost),
                "profit": str(profit),
                "profit_margin_percent": str(_calc_margin(rev, profit)),
            })

        total_profit = total_revenue - total_cost
        margin = _calc_margin(total_revenue, total_profit)

        report = OrderReport.objects.create(
            order_id=order_id,
            order_code=(meta.get("order_code") or "").strip(),
            customer_name=(meta.get("customer_name") or "").strip(),
            customer_email=(meta.get("customer_email") or "").strip(),
            order_status=((meta.get("status") or "COMPLETED").strip().upper()),
            total_sold=total_sold,
            revenue=total_revenue,
            cost=total_cost,
            profit=total_profit,
            profit_margin_percent=margin,
            items=normalized_items,
        )

        return Response(OrderReportSerializer(report).data, status=status.HTTP_201_CREATED)


class WorkflowOrderReportDetailView(APIView):
    """
    API xem chi tiết một báo cáo đơn hàng:
    - GET /reports/orders/<id>: Tìm theo ID báo cáo (pk) hoặc order_id.
    """

    @staticmethod
    def get_report(report_id):
        report = OrderReport.objects.filter(pk=report_id).first()
        if report is not None:
            return report
        return get_object_or_404(OrderReport, order_id=report_id)

    @extend_schema(summary="Xóa báo cáo đơn hàng", responses={204: None})
    def delete(self, request, report_id):
        get_object_or_404(OrderReport, pk=report_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        summary="Xem chi tiết báo cáo đơn hàng (GET /reports/orders/{id})",
        responses=OrderReportSerializer,
    )
    def get(self, request, report_id):
        report = self.get_report(report_id)
        return Response(OrderReportSerializer(report).data, status=status.HTTP_200_OK)


class WorkflowProductReportListCreateView(APIView):
    """
    API Báo cáo Sản phẩm theo quy trình bán hàng:
    - GET /reports/products: Thống kê toàn bộ báo cáo sản phẩm lũy kế trong report_db.sqlite3.
    - POST /reports/products: Ghi nhận & cộng dồn báo cáo sản phẩm từ danh sách {product_id, total_sold, revenue, cost}.
    """

    @extend_schema(
        operation_id="reports_products_list",
        summary="Thống kê danh sách báo cáo sản phẩm (GET /reports/products)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        reports = list(ProductReport.objects.all())
        product_map = _fetch_product_map_soft()

        serialized_rows = []
        total_sold = 0
        total_revenue = Decimal("0.00")
        total_cost = Decimal("0.00")

        for r in reports:
            total_sold += r.total_sold
            total_revenue += r.revenue
            total_cost += r.cost
            row = ProductReportSerializer(r).data
            p_info = product_map.get(r.product_id)
            row["current_stock"] = p_info.get("stock_quantity") if p_info else None
            if not row["product_name"] and p_info:
                row["product_name"] = p_info.get("name", "")
            if not row["sku"] and p_info:
                row["sku"] = p_info.get("sku", "")
            serialized_rows.append(row)

        total_profit = total_revenue - total_cost
        margin = _calc_margin(total_revenue, total_profit)

        return Response(
            {
                "count": len(serialized_rows),
                "summary": {
                    "product_count": len(serialized_rows),
                    "total_sold": total_sold,
                    "total_revenue": str(total_revenue),
                    "total_cost": str(total_cost),
                    "total_profit": str(total_profit),
                    "profit_margin_percent": str(margin),
                },
                "reports": serialized_rows,
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        summary="Tạo / cộng dồn báo cáo sản phẩm (POST /reports/products)",
        description=(
            "Nhận danh sách {product_id, total_sold, revenue, cost} (mảng trực tiếp hoặc object có key `items`) "
            "để tạo mới hoặc cộng dồn số liệu bán hàng, doanh thu, chi phí và lợi nhuận cho từng sản phẩm."
        ),
        request=ProductReportCreateSerializer,
        responses={201: OpenApiTypes.OBJECT},
        examples=[
            OpenApiExample(
                "Tạo / cập nhật báo cáo sản phẩm",
                value={
                    "items": [
                        {
                            "product_id": 1,
                            "total_sold": 2,
                            "revenue": 59980000,
                            "cost": 49000000,
                        },
                        {
                            "product_id": 3,
                            "total_sold": 1,
                            "revenue": 6990000,
                            "cost": 5200000,
                        },
                    ]
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request):
        _, raw_items, err_resp = _load_report_input(request.data, ProductReportCreateSerializer)
        if err_resp is not None:
            return err_resp

        product_map = _fetch_product_map_soft()
        updated_reports = []

        with transaction.atomic():
            for entry in raw_items:
                pid = entry["product_id"]
                qty = int(entry["total_sold"])
                rev = Decimal(str(entry["revenue"]))
                cost = Decimal(str(entry["cost"]))
                p_info = product_map.get(pid, {})
                p_name = (entry.get("product_name") or "").strip() or p_info.get("name") or f"Sản phẩm #{pid}"
                sku = (entry.get("sku") or "").strip() or p_info.get("sku") or ""

                report, created = ProductReport.objects.select_for_update().get_or_create(
                    product_id=pid,
                    defaults={
                        "product_name": p_name,
                        "sku": sku,
                        "total_sold": qty,
                        "revenue": rev,
                        "cost": cost,
                        "profit": rev - cost,
                        "profit_margin_percent": _calc_margin(rev, rev - cost),
                        "orders_count": 1,
                    },
                )
                if not created:
                    report.total_sold += qty
                    report.revenue += rev
                    report.cost += cost
                    report.profit = report.revenue - report.cost
                    report.profit_margin_percent = _calc_margin(report.revenue, report.profit)
                    report.orders_count += 1
                    if p_name and (not report.product_name or report.product_name.startswith("Sản phẩm #")):
                        report.product_name = p_name
                    if sku and not report.sku:
                        report.sku = sku
                    report.save()

                row = ProductReportSerializer(report).data
                row["current_stock"] = p_info.get("stock_quantity") if p_info else None
                updated_reports.append(row)

        return Response(
            {
                "message": f"Đã cập nhật báo cáo cho {len(updated_reports)} sản phẩm thành công.",
                "count": len(updated_reports),
                "reports": updated_reports,
            },
            status=status.HTTP_201_CREATED,
        )


class WorkflowProductReportDetailView(APIView):
    """
    API xem chi tiết báo cáo của một sản phẩm:
    - GET /reports/products/<id>: Tìm theo product_id (ưu tiên) hoặc ID bản ghi báo cáo (pk).
    """

    @staticmethod
    def get_report(report_id):
        report = ProductReport.objects.filter(product_id=report_id).first()
        if report is not None:
            return report
        return get_object_or_404(ProductReport, pk=report_id)

    @extend_schema(summary="Xóa báo cáo sản phẩm", responses={204: None})
    def delete(self, request, report_id):
        get_object_or_404(ProductReport, product_id=report_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        summary="Xem chi tiết báo cáo sản phẩm (GET /reports/products/{id})",
        responses=ProductReportSerializer,
    )
    def get(self, request, report_id):
        report = self.get_report(report_id)

        data = ProductReportSerializer(report).data
        product_map = _fetch_product_map_soft()
        p_info = product_map.get(report.product_id)
        data["current_stock"] = p_info.get("stock_quantity") if p_info else None
        return Response(data, status=status.HTTP_200_OK)


class SummaryReportApiView(APIView):
    """
    API báo cáo tổng hợp toàn hệ thống (legacy /api/reports/summary/):
    Số lượng hàng tồn, hàng bán được, doanh thu, chi phí, lợi nhuận.
    """

    @extend_schema(
        summary="Báo cáo tổng hợp toàn hệ thống (động từ Product & Order Service)",
        parameters=[
            OpenApiParameter("status", str, description="Lọc theo trạng thái đơn hàng"),
            OpenApiParameter("save", bool, description="Lưu snapshot vào DB nếu true"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        status_filter = request.query_params.get("status")
        try:
            data = build_summary_report(status_filter=status_filter)
        except ExternalServiceError as e:
            return Response({"error": e.message}, status=e.status_code)

        if _should_save(request):
            snapshot = save_report_snapshot(ReportType.SUMMARY, data, status_filter or "")
            data["saved_snapshot_code"] = snapshot.report_code

        return Response(data, status=status.HTTP_200_OK)


class ProductReportApiView(APIView):
    """
    API báo cáo thống kê động theo từng sản phẩm (/api/reports/products/):
    Số lượng tồn kho, số lượng đã bán, doanh thu, chi phí, lợi nhuận theo từng sản phẩm.
    """

    @extend_schema(
        summary="Báo cáo động theo từng sản phẩm (/api/reports/products/)",
        parameters=[
            OpenApiParameter("status", str, description="Lọc theo trạng thái đơn"),
            OpenApiParameter("product_id", int, description="Lọc theo ID sản phẩm"),
            OpenApiParameter("save", bool, description="Lưu snapshot nếu true"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        status_filter = request.query_params.get("status")
        product_id_raw = request.query_params.get("product_id")
        product_id_filter = None
        if product_id_raw:
            try:
                product_id_filter = int(product_id_raw)
            except ValueError:
                return Response(
                    {"error": "Tham số product_id phải là số nguyên."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        try:
            data = build_product_report(
                status_filter=status_filter,
                product_id_filter=product_id_filter,
            )
        except ExternalServiceError as e:
            return Response({"error": e.message}, status=e.status_code)

        if _should_save(request):
            snapshot = save_report_snapshot(ReportType.BY_PRODUCT, data, status_filter or "")
            data["saved_snapshot_code"] = snapshot.report_code

        return Response(data, status=status.HTTP_200_OK)


class OrderReportApiView(APIView):
    """
    API báo cáo thống kê động theo từng đơn hàng (/api/reports/orders/):
    Số lượng bán, doanh thu, chi phí, lợi nhuận theo từng đơn hàng và từng sản phẩm trong đơn.
    """

    @extend_schema(
        summary="Báo cáo động theo từng đơn hàng (/api/reports/orders/)",
        parameters=[
            OpenApiParameter("status", str, description="Lọc theo trạng thái đơn"),
            OpenApiParameter("order_id", int, description="Lọc theo ID đơn hàng"),
            OpenApiParameter("save", bool, description="Lưu snapshot nếu true"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request):
        status_filter = request.query_params.get("status")
        order_id_raw = request.query_params.get("order_id")
        order_id_filter = None
        if order_id_raw:
            try:
                order_id_filter = int(order_id_raw)
            except ValueError:
                return Response(
                    {"error": "Tham số order_id phải là số nguyên."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        try:
            data = build_order_report(
                status_filter=status_filter,
                order_id_filter=order_id_filter,
            )
        except ExternalServiceError as e:
            return Response({"error": e.message}, status=e.status_code)

        if _should_save(request):
            snapshot = save_report_snapshot(ReportType.BY_ORDER, data, status_filter or "")
            data["saved_snapshot_code"] = snapshot.report_code

        return Response(data, status=status.HTTP_200_OK)


class ReportSnapshotListApiView(APIView):
    """
    API xem danh sách các bản lưu báo cáo trong cơ sở dữ liệu riêng (report_db.sqlite3).
    """

    @extend_schema(
        summary="Danh sách bản chụp báo cáo (snapshots)",
        parameters=[OpenApiParameter("report_type", str, description="SUMMARY | BY_PRODUCT | BY_ORDER")],
        responses=ReportSnapshotSerializer(many=True),
    )
    def get(self, request):
        queryset = ReportSnapshot.objects.all()
        report_type = request.query_params.get("report_type")
        if report_type:
            queryset = queryset.filter(report_type=report_type.upper())
        return Response(ReportSnapshotSerializer(queryset, many=True).data, status=status.HTTP_200_OK)


class ReportSnapshotGenerateApiView(APIView):
    """
    API lập và lưu bản chụp báo cáo mới vào cơ sở dữ liệu riêng của Report Service.
    """

    @extend_schema(
        summary="Tạo bản chụp báo cáo mới",
        request=GenerateSnapshotInputSerializer,
        responses={201: ReportSnapshotSerializer},
    )
    def post(self, request):
        serializer = GenerateSnapshotInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report_type = serializer.validated_data["report_type"]
        status_filter = serializer.validated_data.get("status", "").strip() or None

        try:
            if report_type == ReportType.SUMMARY:
                data = build_summary_report(status_filter=status_filter)
            elif report_type == ReportType.BY_PRODUCT:
                data = build_product_report(status_filter=status_filter)
            else:
                data = build_order_report(status_filter=status_filter)
        except ExternalServiceError as e:
            return Response({"error": e.message}, status=e.status_code)

        snapshot = save_report_snapshot(report_type, data, status_filter or "")
        return Response(ReportSnapshotSerializer(snapshot).data, status=status.HTTP_201_CREATED)


class ReportSnapshotDetailApiView(APIView):
    """
    API xem chi tiết hoặc xóa bản lưu báo cáo.
    """

    @extend_schema(summary="Xem chi tiết bản chụp báo cáo", responses=ReportSnapshotSerializer)
    def get(self, request, snapshot_id):
        snapshot = get_object_or_404(ReportSnapshot, pk=snapshot_id)
        return Response(ReportSnapshotSerializer(snapshot).data, status=status.HTTP_200_OK)

    @extend_schema(summary="Xóa bản chụp báo cáo", responses={200: OpenApiTypes.OBJECT})
    def delete(self, request, snapshot_id):
        snapshot = get_object_or_404(ReportSnapshot, pk=snapshot_id)
        code = snapshot.report_code
        snapshot.delete()
        return Response(
            {"message": f"Đã xóa bản lưu báo cáo {code} thành công."},
            status=status.HTTP_200_OK,
        )
