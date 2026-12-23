from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ['id', 'created_at', 'username', 'role', 'action', 'run_ref', 'run_month', 'payslip_ref',
                  'employee_code', 'detail', 'record_count', 'file_name', 'sha256', 'ip_address', 'user_agent']
        read_only_fields = fields