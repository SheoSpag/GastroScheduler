"""The time clock, asking who can cover a shift, and notices on the telephone

Nothing changes until somebody switches it on: no branch has the clock. Going back forgets the hours that
were marked, so download them first.

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def _id():
    return sa.Column("id", sa.Integer, primary_key=True)

def _to(table, column, on_delete, **options):
    return sa.Column(column, sa.Integer, sa.ForeignKey(f"{table}.id", ondelete=on_delete), **options)


def upgrade():
    op.add_column("branch", sa.Column("clock_enabled", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("branch", sa.Column("latitude", sa.Float))
    op.add_column("branch", sa.Column("longitude", sa.Float))
    op.add_column("branch", sa.Column("clock_radius", sa.Integer, nullable=False, server_default="50"))
    op.add_column("branch", sa.Column("clock_networks", sa.JSON))
    op.create_check_constraint("ck_branch_clock", "branch", "clock_radius BETWEEN 25 AND 1000 AND (latitude IS NULL) = (longitude IS NULL)")
    op.add_column("lock", sa.Column("missed_minutes", sa.Integer))
    op.add_column("lock", sa.Column("reason_before", postgresql.ENUM(name="lockreason", create_type=False)))

    op.create_table(
        "time_entry",
        _id(),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("started_at", sa.DateTime, nullable=False),
        sa.Column("ended_at", sa.DateTime),
        sa.Column("is_running", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("start_proof", sa.String, nullable=False),
        sa.Column("end_proof", sa.String),
        sa.Column("planned_start", sa.DateTime),
        sa.Column("planned_end", sa.DateTime),
        sa.Column("review", sa.String, nullable=False, server_default="fine"),
        sa.Column("approved_at", sa.DateTime),
        sa.Column("note", sa.String),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        _to("account", "approved_by_id", "SET NULL"),
        _to("employee", "employee_id", "CASCADE", nullable=False),
        _to("branch", "branch_id", "CASCADE", nullable=False),
        sa.CheckConstraint("review IN ('fine', 'pending', 'rejected')", name="ck_time_entry_review"),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_time_entry_end"),
        sa.CheckConstraint("NOT is_running OR ended_at IS NULL", name="ck_time_entry_running"),
    )
    op.create_index("ix_time_entry_approved_by_id", "time_entry", ["approved_by_id"])
    op.create_index("ix_time_entry_employee_id_date", "time_entry", ["employee_id", "date"])
    op.create_index("ix_time_entry_branch_id_date", "time_entry", ["branch_id", "date"])
    op.create_index("ix_time_entry_running", "time_entry", ["employee_id"], unique=True, postgresql_where=sa.text("is_running"))
    op.create_table(
        "time_break",
        _id(),
        sa.Column("started_at", sa.DateTime, nullable=False),
        sa.Column("ended_at", sa.DateTime),
        _to("time_entry", "entry_id", "CASCADE", nullable=False),
        sa.CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="ck_time_break_end"),
    )
    op.create_index("ix_time_break_entry_id", "time_break", ["entry_id"])

    op.create_table(
        "cover_request",
        _id(),
        sa.Column("status", sa.String, nullable=False, server_default="open"),
        sa.Column("date", sa.Date, nullable=False),
        sa.Column("start_date_time", sa.DateTime, nullable=False),
        sa.Column("end_date_time", sa.DateTime, nullable=False),
        sa.Column("area_name", sa.String, nullable=False),
        sa.Column("role_name", sa.String, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("closed_at", sa.DateTime),
        _to("shift", "shift_id", "SET NULL"),
        _to("branch", "branch_id", "CASCADE", nullable=False),
        _to("account", "created_by_id", "SET NULL"),
        _to("employee", "absent_id", "SET NULL"),
        _to("employee", "covered_by_id", "SET NULL"),
        sa.CheckConstraint("status IN ('open', 'filled', 'cancelled')", name="ck_cover_request_status"),
    )
    for column in ("shift_id", "created_by_id", "absent_id", "covered_by_id"):
        op.create_index(f"ix_cover_request_{column}", "cover_request", [column])
    op.create_index("ix_cover_request_branch_id_date", "cover_request", ["branch_id", "date"])
    op.create_index("ix_cover_request_open", "cover_request", ["shift_id"], unique=True, postgresql_where=sa.text("status = 'open'"))
    op.create_table(
        "cover_answer",
        _id(),
        sa.Column("answer", sa.String),
        sa.Column("answered_at", sa.DateTime),
        sa.Column("is_told", sa.Boolean, nullable=False, server_default=sa.false()),
        _to("cover_request", "request_id", "CASCADE", nullable=False),
        _to("employee", "employee_id", "CASCADE", nullable=False),
        sa.UniqueConstraint("request_id", "employee_id", name="cover_answer_request_id_employee_id_key"),
        sa.CheckConstraint("answer IN ('yes', 'no')", name="ck_cover_answer_answer"),
    )
    op.create_index("ix_cover_answer_employee_id", "cover_answer", ["employee_id"])

    op.create_table(
        "push_subscription",
        _id(),
        sa.Column("endpoint", sa.String, nullable=False, unique=True),
        sa.Column("public_key", sa.String, nullable=False),
        sa.Column("secret", sa.String, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        _to("account", "account_id", "CASCADE", nullable=False),
    )
    op.create_index("ix_push_subscription_account_id", "push_subscription", ["account_id"])
    op.create_table(
        "push",
        _id(),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("data", sa.JSON, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        _to("push_subscription", "subscription_id", "CASCADE", nullable=False),
    )
    op.create_index("ix_push_next_attempt_at", "push", ["next_attempt_at"])
    op.create_index("ix_push_subscription_id", "push", ["subscription_id"])


def downgrade():
    for table in ("push", "push_subscription", "cover_answer", "cover_request", "time_break", "time_entry"):
        op.drop_table(table)
    op.drop_column("lock", "reason_before")
    op.drop_column("lock", "missed_minutes")
    op.drop_constraint("ck_branch_clock", "branch")
    for column in ("clock_networks", "clock_radius", "longitude", "latitude", "clock_enabled"):
        op.drop_column("branch", column)
