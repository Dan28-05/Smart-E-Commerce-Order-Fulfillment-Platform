from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from reports.client import ExternalServiceError
from reports.models import ReportSnapshot, ReportType
from reports.serializers import GenerateSnapshotInputSerializer, ReportSnapshotSerializer
from reports.services import (
    build_order_report,
    build_product_report,
    build_summary_report,
    save_report_snapshot,
)


def _should_save(request) -> bool:
    return request.query_params.get("save", "").lower() in ("true", "1", "yes")


class SummaryReportApiView(APIView):
    """
    API báo cáo tổng hợp toàn hệ thống:
    Số lượng hàng tồn, hàng bán được, doanh thu, chi phí, lợi nhuận.
    """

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
    API báo cáo thống kê theo từng sản phẩm:
    Số lượng tồn kho, số lượng đã bán, doanh thu, chi phí, lợi nhuận theo từng sản phẩm.
    """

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
    API báo cáo thống kê theo từng đơn hàng:
    Số lượng bán, doanh thu, chi phí, lợi nhuận theo từng đơn hàng và từng sản phẩm trong đơn.
    """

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

    def get(self, request, snapshot_id):
        snapshot = get_object_or_404(ReportSnapshot, pk=snapshot_id)
        return Response(ReportSnapshotSerializer(snapshot).data, status=status.HTTP_200_OK)

    def delete(self, request, snapshot_id):
        snapshot = get_object_or_404(ReportSnapshot, pk=snapshot_id)
        code = snapshot.report_code
        snapshot.delete()
        return Response(
            {"message": f"Đã xóa bản lưu báo cáo {code} thành công."},
            status=status.HTTP_200_OK,
        )
