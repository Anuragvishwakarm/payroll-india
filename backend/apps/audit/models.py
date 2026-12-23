from django.conf import settings
from django.db import models

from apps.core.models import TenantModel


class AuditLog(TenantModel):
    """Append-only: a database trigger refuses any update or delete."""

    class Action(models.TextChoices):
        PAYSLIP_PDF = 'payslip_pdf', 'Payslip PDF downloaded'
        PAYSLIPS_ZIP = 'payslips_zip', 'Payslips ZIP downloaded'
        BANK_FILE = 'bank_file', 'Bank file downloaded'
        SALARY_REGISTER = 'salary_register', 'Salary register downloaded'
        RUN_APPROVED = 'run_approved', 'Payroll run approved'
        RUN_REOPENED = 'run_reopened', 'Payroll run reopened'
        RUN_LOCKED = 'run_locked', 'Payroll run locked'
        PF_ECR = 'pf_ecr', 'PF ECR downloaded'
        ESI_RETURN = 'esi_return', 'ESI return downloaded'
        PT_CHALLAN = 'pt_challan', 'PT challan data downloaded'
        TDS_RETURN = 'tds_return', 'TDS return data downloaded'
        VARIANCE_REPORT = 'variance_report', 'Variance report downloaded'
        SETTLEMENT_APPROVED = 'settlement_approved', 'Settlement approved'
        SETTLEMENT_REOPENED = 'settlement_reopened', 'Settlement reopened'
        SETTLEMENT_LOCKED = 'settlement_locked', 'Settlement locked'
        NOTICE_WAIVER = 'notice_waiver', 'Notice recovery waived or restored'
        SETTLEMENT_PDF = 'settlement_pdf', 'Settlement statement downloaded'
        SETTLEMENT_BANK = 'settlement_bank', 'Settlement bank file downloaded'
        DECLARATION_VERIFIED = 'decl_verified', 'Tax declaration verified'
        DECLARATION_REJECTED = 'decl_rejected', 'Tax declaration rejected'
        DECLARATION_UNVERIFIED = 'decl_unverified', 'Tax declaration reopened'
        REGIME_CHANGED = 'regime_changed', 'Tax regime changed'
        USER_CREATED = 'user_created', 'User created'
        USER_UPDATED = 'user_updated', 'User changed'
        USER_ACTIVATED = 'user_activated', 'User activated'
        USER_DEACTIVATED = 'user_deactivated', 'User deactivated'
        USER_PASSWORD_RESET = 'user_password_reset', 'User password reset'
        ADJUSTMENT_ADDED = 'adjustment_added', 'Payroll adjustment added'
        ADJUSTMENT_CHANGED = 'adjustment_changed', 'Payroll adjustment changed'
        ADJUSTMENT_REMOVED = 'adjustment_removed', 'Payroll adjustment removed'
        LOAN_CREATED = 'loan_created', 'Loan created'
        LOAN_CHANGED = 'loan_changed', 'Loan changed'
        LOAN_APPROVED = 'loan_approved', 'Loan approved'
        LOAN_CANCELLED = 'loan_cancelled', 'Loan cancelled'
        LOAN_EMI_SKIPPED = 'loan_emi_skipped', 'Loan EMI skipped'
        LOAN_CLOSED = 'loan_closed', 'Loan closed'
        BONUS_CALCULATED = 'bonus_calculated', 'Statutory bonus calculated'
        BONUS_LINE_CHANGED = 'bonus_line_changed', 'Statutory bonus line changed'
        BONUS_POSTED = 'bonus_posted', 'Statutory bonus posted'
        BONUS_DELETED = 'bonus_deleted', 'Statutory bonus run deleted'
        LWF_RULE_ADDED = 'lwf_rule_added', 'LWF rule added'
        LWF_RULE_CHANGED = 'lwf_rule_changed', 'LWF rule changed'
        LWF_RULE_REMOVED = 'lwf_rule_removed', 'LWF rule removed'
        LWF_STATEMENT = 'lwf_statement', 'LWF statement downloaded'
        ARREARS_CALCULATED = 'arrears_calculated', 'Arrears calculated'
        ARREARS_LINE_CHANGED = 'arrears_line_changed', 'Arrears line changed'
        ARREARS_POSTED = 'arrears_posted', 'Arrears posted'
        ARREARS_DELETED = 'arrears_deleted', 'Arrears statement deleted'
        OT_RATE_CHANGED = 'ot_rate_changed', 'Overtime rate changed'
        ADJUSTMENT_BULK = 'adjustment_bulk', 'Payroll adjustments uploaded'
        LOAN_POLICY_CHANGED = 'loan_policy_set', 'Loan policy changed'
        LOAN_STATEMENT = 'loan_statement', 'Loan statement downloaded'
        BONUS_STATEMENT = 'bonus_statement', 'Bonus statement downloaded'
        ARREARS_STATEMENT = 'arrears_statement', 'Arrears statement downloaded'
        PASSWORD_RESET_REQUESTED = 'pwd_reset_requested', 'Password reset link requested'
        PASSWORD_RESET_COMPLETED = 'pwd_reset_completed', 'Password reset completed'
        NOTIFY_CHANGED = 'notify_changed', 'Email notice settings changed'
        SESSIONS_ENDED = 'sessions_ended', 'Signed out of other devices'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    username = models.CharField(max_length=150)   # snapshots, so the entry stays readable later
    role = models.CharField(max_length=20)
    action = models.CharField(max_length=20, choices=Action.choices)
    run_ref = models.PositiveBigIntegerField(null=True, blank=True)       # plain numbers, not foreign keys,
    run_month = models.DateField(null=True, blank=True)                   # so a reopened run can be recalculated
    payslip_ref = models.PositiveBigIntegerField(null=True, blank=True)
    settlement_ref = models.PositiveBigIntegerField(null=True, blank=True)
    detail = models.CharField(max_length=255, blank=True)
    employee_code = models.CharField(max_length=20, blank=True)
    record_count = models.PositiveIntegerField(default=0)
    file_name = models.CharField(max_length=255, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)                  # fingerprint of the file that was served
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['company', '-created_at'])]
