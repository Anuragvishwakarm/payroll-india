from django.db import migrations

PAYSLIP_GUARD = """
CREATE FUNCTION guard_payslip_rows() RETURNS trigger AS $$
DECLARE run_status text;
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN
        SELECT status INTO run_status FROM payroll_payrollrun WHERE id = OLD.run_id;
        IF run_status IN ('approved', 'locked') THEN
            RAISE EXCEPTION 'Payslips of an approved or locked payroll run cannot be changed.' USING ERRCODE = '23000';
        END IF;
    END IF;
    IF TG_OP IN ('INSERT', 'UPDATE') THEN
        SELECT status INTO run_status FROM payroll_payrollrun WHERE id = NEW.run_id;
        IF run_status IN ('approved', 'locked') THEN
            RAISE EXCEPTION 'Payslips of an approved or locked payroll run cannot be changed.' USING ERRCODE = '23000';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
"""

LINE_GUARD = """
CREATE FUNCTION guard_payslip_children() RETURNS trigger AS $$
DECLARE run_status text;
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN
        SELECT r.status INTO run_status FROM payroll_payslip p
            JOIN payroll_payrollrun r ON r.id = p.run_id WHERE p.id = OLD.payslip_id;
        IF run_status IN ('approved', 'locked') THEN
            RAISE EXCEPTION 'Payslip lines of an approved or locked payroll run cannot be changed.' USING ERRCODE = '23000';
        END IF;
    END IF;
    IF TG_OP IN ('INSERT', 'UPDATE') THEN
        SELECT r.status INTO run_status FROM payroll_payslip p
            JOIN payroll_payrollrun r ON r.id = p.run_id WHERE p.id = NEW.payslip_id;
        IF run_status IN ('approved', 'locked') THEN
            RAISE EXCEPTION 'Payslip lines of an approved or locked payroll run cannot be changed.' USING ERRCODE = '23000';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
"""

RUN_GUARD = """
CREATE FUNCTION guard_payroll_run() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status IN ('approved', 'locked') THEN
            RAISE EXCEPTION 'An approved or locked payroll run cannot be deleted.' USING ERRCODE = '23000';
        END IF;
        RETURN OLD;
    END IF;
    IF OLD.status = 'locked' THEN
        RAISE EXCEPTION 'A locked payroll run cannot be changed.' USING ERRCODE = '23000';
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
"""

AUDIT_GUARD = """
CREATE FUNCTION guard_audit_log() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Audit log entries cannot be changed or deleted.' USING ERRCODE = '23000';
END $$ LANGUAGE plpgsql;
"""

TRIGGERS = [  # (trigger, table, events, function)
    ('guard_payslip', 'payroll_payslip', 'INSERT OR UPDATE OR DELETE', 'guard_payslip_rows'),
    ('guard_payslip_line', 'payroll_payslipline', 'INSERT OR UPDATE OR DELETE', 'guard_payslip_children'),
    ('guard_tds_computation', 'taxation_tdscomputation', 'INSERT OR UPDATE OR DELETE', 'guard_tds_rows'),
    ('guard_run', 'payroll_payrollrun', 'UPDATE OR DELETE', 'guard_payroll_run'),
    ('guard_audit', 'audit_auditlog', 'UPDATE OR DELETE', 'guard_audit_log'),
]

TDS_GUARD = LINE_GUARD.replace('guard_payslip_children', 'guard_tds_rows')

FORWARD = [PAYSLIP_GUARD, LINE_GUARD, TDS_GUARD, RUN_GUARD, AUDIT_GUARD] + [
    f'CREATE TRIGGER {name} BEFORE {events} ON {table} FOR EACH ROW EXECUTE FUNCTION {func}();'
    for name, table, events, func in TRIGGERS]

BACKWARD = [f'DROP TRIGGER IF EXISTS {name} ON {table};' for name, table, _, _ in TRIGGERS] + [
    f'DROP FUNCTION IF EXISTS {func}();'
    for func in ('guard_payslip_rows', 'guard_payslip_children', 'guard_tds_rows', 'guard_payroll_run',
                 'guard_audit_log')]


class Migration(migrations.Migration):
    dependencies = [
        ('audit', '0001_initial'),
        ('payroll', '0001_initial'),
        ('taxation', '0001_initial'),
    ]
    operations = [migrations.RunSQL(sql=FORWARD, reverse_sql=BACKWARD)]