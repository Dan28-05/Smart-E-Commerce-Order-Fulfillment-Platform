from rest_framework import serializers
from reports.models import ReportSnapshot, ReportType


class ReportSnapshotSerializer(serializers.ModelSerializer):
    report_type_display = serializers.CharField(source="get_report_type_display", read_only=True)

    class Meta:
        model = ReportSnapshot
        fields = [
            "id",
            "report_code",
            "report_type",
            "report_type_display",
            "filter_status",
            "total_stock_quantity",
            "total_sold_quantity",
            "total_revenue",
            "total_cost",
            "total_profit",
            "payload",
            "created_at",
        ]
        read_only_fields = fields


class GenerateSnapshotInputSerializer(serializers.Serializer):
    report_type = serializers.ChoiceField(choices=ReportType.choices, default=ReportType.SUMMARY)
    status = serializers.CharField(required=False, allow_blank=True, default="")
