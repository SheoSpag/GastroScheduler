"""Published schedules, access for employees, requests, rules of each company, emails to send and activity

Nothing that exists changes its meaning: companies keep the rules, the currency and the time zone that the
application had fixed until now, and no week is published until someone publishes it.
Going back deletes everything these tables have, and the accounts of the employees.

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

OLD_ROLES = "(role = 'owner' AND branch_id IS NULL) OR (role = 'manager' AND branch_id IS NOT NULL)"
NEW_ROLES = (
    "(role = 'owner' AND branch_id IS NULL AND employee_id IS NULL) OR (role = 'manager' AND branch_id IS NOT NULL AND employee_id IS NULL)"
    " OR (role = 'employee' AND branch_id IS NULL AND employee_id IS NOT NULL)"
)
COMPANY_CHECKS = {
    "company_shift_check": "min_shift_minutes BETWEEN 60 AND max_shift_minutes AND max_shift_minutes <= 600",
    "company_rest_check": "min_rest_minutes BETWEEN 660 AND 1440",
    "company_week_check": "max_days_per_week BETWEEN 1 AND 6 AND max_week_minutes BETWEEN 60 AND 3600",
    "company_days_check": "notice_days BETWEEN 0 AND 28 AND (retention_months IS NULL OR retention_months BETWEEN 6 AND 120)",
    "company_subscription_check": "subscription IN ('none', 'trial', 'active', 'past_due', 'canceled')",
}
COMPANY_COLUMNS = (
    sa.Column("time_zone", sa.String, nullable=False, server_default="Europe/Berlin"),
    sa.Column("currency", sa.String, nullable=False, server_default="EUR"),
    sa.Column("min_shift_minutes", sa.Integer, nullable=False, server_default="240"),
    sa.Column("max_shift_minutes", sa.Integer, nullable=False, server_default="480"),
    sa.Column("min_rest_minutes", sa.Integer, nullable=False, server_default="660"),
    sa.Column("max_days_per_week", sa.Integer, nullable=False, server_default="6"),
    sa.Column("max_week_minutes", sa.Integer, nullable=False, server_default="2880"),
    sa.Column("notice_days", sa.Integer, nullable=False, server_default="4"),
    sa.Column("breaks_paid", sa.Boolean, nullable=False, server_default=sa.true()),
    sa.Column("retention_months", sa.Integer),
    sa.Column("is_suspended", sa.Boolean, nullable=False, server_default=sa.false()),
    sa.Column("subscription", sa.String, nullable=False, server_default="none"),
    sa.Column("paid_until", sa.Date),
)
NEW_TABLES = ("audit_entry", "mail", "notification", "announcement", "published_shift", "schedule_version", "area_peak")


def _id():
    return sa.Column("id", sa.Integer, primary_key=True)

def _link(column, target, ondelete="CASCADE", index=True, **options):
    return sa.Column(column, sa.Integer, sa.ForeignKey(target, ondelete=ondelete), nullable=ondelete == "SET NULL", index=index, **options)

def _moment(column, nullable=False):
    return sa.Column(column, sa.DateTime, nullable=nullable)


def upgrade():
    for column in COMPANY_COLUMNS:
        op.add_column("company", column)
    # Until now everything was shown in Argentine pesos, with the time of Buenos Aires.
    op.execute("UPDATE company SET time_zone = 'America/Argentina/Buenos_Aires', currency = 'ARS'")
    for name, condition in COMPANY_CHECKS.items():
        op.create_check_constraint(name, "company", condition)

    op.add_column("employee", sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()))
    op.add_column("employee", sa.Column("is_minor", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("shift", sa.Column("is_pinned", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("shift", sa.Column("version", sa.Integer, nullable=False, server_default="1"))

    op.add_column("account", sa.Column("employee_id", sa.Integer))
    op.create_foreign_key("account_employee_id_fkey", "account", "employee", ["employee_id"], ["id"], ondelete="CASCADE")
    op.create_unique_constraint("account_employee_id_key", "account", ["employee_id"])
    op.add_column("account", sa.Column("language", sa.String, nullable=False, server_default="es"))
    op.add_column("account", sa.Column("email_notifications", sa.Boolean, nullable=False, server_default=sa.true()))
    op.add_column("account", sa.Column("mail_failed", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("account", sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.text("(now() AT TIME ZONE 'utc')")))
    op.alter_column("account", "created_at", server_default=None)
    op.drop_constraint("account_role_check", "account", type_="check")
    op.create_check_constraint("account_role_check", "account", NEW_ROLES)

    op.create_table(
        "time_off_request", _id(),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("first_date", sa.Date, nullable=False),
        sa.Column("last_date", sa.Date, nullable=False),
        sa.Column("note", sa.String),
        sa.Column("status", sa.String, nullable=False, server_default="pending"),
        sa.Column("answer", sa.String),
        _moment("created_at"), _moment("decided_at", nullable=True),
        _link("decided_by_id", "account.id", "SET NULL"), _link("employee_id", "employee.id"),
        sa.CheckConstraint("kind IN ('vacation', 'unavailable')", name="time_off_request_kind_check"),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'cancelled')", name="time_off_request_status_check"),
        sa.CheckConstraint("first_date <= last_date", name="time_off_request_dates_check"),
    )
    op.add_column("lock", sa.Column("request_id", sa.Integer))
    op.create_foreign_key("lock_request_id_fkey", "lock", "time_off_request", ["request_id"], ["id"], ondelete="CASCADE")
    op.create_index("ix_lock_request_id", "lock", ["request_id"])

    op.create_table(
        "area_peak", _id(),
        sa.Column("week_day", sa.Integer, nullable=False),
        sa.Column("start_time", sa.Time, nullable=False),
        sa.Column("end_time", sa.Time, nullable=False),
        sa.Column("minimum_staff", sa.Integer, nullable=False),
        _link("area_id", "area.id"),
        sa.CheckConstraint("week_day BETWEEN 0 AND 6 AND minimum_staff >= 0", name="area_peak_check"),
    )
    op.create_table(
        "schedule_version", _id(),
        sa.Column("week_start", sa.Date, nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("is_current", sa.Boolean, nullable=False, server_default=sa.true()),
        _moment("published_at"),
        sa.Column("changes", sa.JSON, nullable=False),
        _link("published_by_id", "account.id", "SET NULL"), _link("branch_id", "branch.id", index=False),
        sa.UniqueConstraint("branch_id", "week_start", "number", name="schedule_version_number_key"),
    )
    op.create_index("ix_schedule_version_current", "schedule_version", ["branch_id", "week_start"], unique=True, postgresql_where=sa.text("is_current"))
    op.create_table(
        "published_shift", _id(),
        _moment("start_date_time"), _moment("end_date_time"),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("break_minutes", sa.Integer, nullable=False),
        sa.Column("area_name", sa.String, nullable=False),
        sa.Column("role_name", sa.String, nullable=False),
        sa.Column("role_id", sa.Integer, nullable=False),
        _link("employee_id", "employee.id", "SET NULL", index=False), _link("version_id", "schedule_version.id"),
    )
    op.create_index("ix_published_shift_employee_id_date", "published_shift", ["employee_id", "date"])
    op.create_table(
        "announcement", _id(),
        sa.Column("title", sa.String, nullable=False),
        sa.Column("body", sa.String, nullable=False),
        sa.Column("expires_on", sa.Date),
        _moment("created_at"), _link("branch_id", "branch.id"),
    )
    op.create_table(
        "notification", _id(),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("data", sa.JSON, nullable=False),
        _moment("created_at"), _moment("read_at", nullable=True), _link("account_id", "account.id"),
    )
    op.create_table(
        "mail", _id(),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("data", sa.JSON, nullable=False),
        sa.Column("to_email", sa.String),
        sa.Column("status", sa.String, nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        _moment("next_attempt_at"), _moment("created_at"), _link("account_id", "account.id"),
    )
    op.create_index("ix_mail_status_next_attempt_at", "mail", ["status", "next_attempt_at"])
    op.create_table(
        "audit_entry", _id(),
        sa.Column("action", sa.String, nullable=False),
        sa.Column("entity_id", sa.Integer),
        sa.Column("data", sa.JSON, nullable=False),
        sa.Column("actor", sa.String, nullable=False),
        _moment("created_at"),
        _link("account_id", "account.id", "SET NULL"), _link("company_id", "company.id", index=False),
    )
    op.create_index("ix_audit_entry_company_id_id", "audit_entry", ["company_id", "id"])


def downgrade():
    for table in NEW_TABLES:
        op.drop_table(table)
    op.drop_column("lock", "request_id")
    op.drop_table("time_off_request")

    op.execute("DELETE FROM account WHERE role = 'employee'")
    op.drop_constraint("account_role_check", "account", type_="check")
    op.create_check_constraint("account_role_check", "account", OLD_ROLES)
    for column in ("created_at", "mail_failed", "email_notifications", "language", "employee_id"):
        op.drop_column("account", column)
    for table, column in (("shift", "version"), ("shift", "is_pinned"), ("employee", "is_minor"), ("employee", "is_active")):
        op.drop_column(table, column)
    for name in COMPANY_CHECKS:
        op.drop_constraint(name, "company", type_="check")
    for column in COMPANY_COLUMNS:
        op.drop_column("company", column.name)
