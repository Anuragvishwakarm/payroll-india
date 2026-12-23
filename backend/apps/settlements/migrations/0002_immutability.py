from django.db import migrations

SETTLEMENT_GUARD = """
CREATE FUNCTION guard_settlement() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status IN ('approved', 'locked') THEN
            RAISE EXCEPTION 'An approved or locked settlement cannot be deleted.' USING ERRCODE = '23000';
        END IF;
        RETURN OLD;
    END IF;
    IF OLD.status = 'locked' THEN
        RAISE EXCEPTION 'A locked settlement cannot be changed.' USING ERRCODE = '23000';
    END IF;
    IF OLD.status = 'approved' AND NEW.status = 'approved' THEN
        RAISE EXCEPTION 'An approved settlement cannot be changed. Reopen it first.' USING ERRCODE = '23000';
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
"""

CHILD_GUARD = """
CREATE FUNCTION guard_settlement_children() RETURNS trigger AS $$
DECLARE parent_status text;
BEGIN
    IF TG_OP IN ('UPDATE', 'DELETE') THEN
        SELECT status INTO parent_status FROM settlements_settlement WHERE id = OLD.settlement_id;
        IF parent_status IN ('approved', 'locked') THEN
            RAISE EXCEPTION 'Lines and items of an approved or locked settlement cannot be changed.' USING ERRCODE = '23000';
        END IF;
    END IF;
    IF TG_OP IN ('INSERT', 'UPDATE') THEN
        SELECT status INTO parent_status FROM settlements_settlement WHERE id = NEW.settlement_id;
        IF parent_status IN ('approved', 'locked') THEN
            RAISE EXCEPTION 'Lines and items of an approved or locked settlement cannot be changed.' USING ERRCODE = '23000';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
"""

TRIGGERS = [  # (trigger, table, events, function)
    ('guard_settlement', 'settlements_settlement', 'UPDATE OR DELETE', 'guard_settlement'),
    ('guard_settlement_line', 'settlements_settlementline', 'INSERT OR UPDATE OR DELETE', 'guard_settlement_children'),
    ('guard_settlement_item', 'settlements_settlementitem', 'INSERT OR UPDATE OR DELETE', 'guard_settlement_children'),
]

FORWARD = [SETTLEMENT_GUARD, CHILD_GUARD] + [
    f'CREATE TRIGGER {name} BEFORE {events} ON {table} FOR EACH ROW EXECUTE FUNCTION {func}();'
    for name, table, events, func in TRIGGERS]

BACKWARD = [f'DROP TRIGGER IF EXISTS {name} ON {table};' for name, table, _, _ in TRIGGERS] + [
    'DROP FUNCTION IF EXISTS guard_settlement();', 'DROP FUNCTION IF EXISTS guard_settlement_children();']


class Migration(migrations.Migration):
    dependencies = [('settlements', '0001_initial')]
    operations = [migrations.RunSQL(sql=FORWARD, reverse_sql=BACKWARD)]