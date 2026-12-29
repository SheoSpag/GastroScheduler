"""The tables exactly as create_all made them before there were migrations

Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _id():
    return sa.Column("id", sa.Integer, primary_key=True)

def _parent(column, target):
    return sa.Column(column, sa.Integer, sa.ForeignKey(target, ondelete="CASCADE"), nullable=False)


def upgrade():
    op.create_table("company", _id(), sa.Column("name", sa.String, nullable=False))
    op.create_table("branch", _id(), sa.Column("address", sa.String, nullable=False), _parent("company_id", "company.id"))
    op.create_table(
        "area",
        _id(),
        sa.Column("opening_time", sa.Time, nullable=False),
        sa.Column("closing_time", sa.Time, nullable=False),
        sa.Column("minimum_staff", sa.Integer),
        sa.Column("maximum_staff", sa.Integer, nullable=False),
        sa.Column("name", sa.String, nullable=False),
        _parent("branch_id", "branch.id"),
    )
    op.create_table(
        "branch_managers",
        _id(),
        sa.Column("email", sa.String, nullable=False),
        sa.Column("hashed_password", sa.String, nullable=False),
        sa.Column("branch_id", sa.Integer, sa.ForeignKey("branch.id"), nullable=False),
        sa.Column("is_verified", sa.Boolean),
    )
    op.create_index("ix_branch_managers_email", "branch_managers", ["email"], unique=True)
    op.create_table(
        "day_setting",
        sa.Column("week_day", sa.Integer, nullable=False),
        sa.Column("morning_intensity", sa.Integer),
        sa.Column("afternoon_intensity", sa.Integer),
        sa.Column("evening_intensity", sa.Integer),
        sa.Column("opening", sa.Time, nullable=False),
        sa.Column("closing", sa.Time, nullable=False),
        _parent("branch_id", "branch.id"),
        sa.PrimaryKeyConstraint("branch_id", "week_day"),
    )
    op.create_table(
        "employee",
        _id(),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("hourly_wage", sa.Float),
        sa.Column("monthly_hours", sa.Integer, nullable=False),
        _parent("branch_id", "branch.id"),
    )
    op.create_table(
        "lock",
        _id(),
        sa.Column("locked_date", sa.Date, nullable=False),
        sa.Column("note", sa.String),
        sa.Column("lock_reason", sa.Enum("WISH", "VACATION", "SICK", name="lockreason")),
        sa.Column("created_at", sa.DateTime),
        _parent("employee_id", "employee.id"),
        sa.UniqueConstraint("employee_id", "locked_date"),
    )
    op.create_table("role", _id(), sa.Column("name", sa.String), _parent("area_id", "area.id"))
    op.create_table(
        "employee_role",
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employee.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role_id", sa.Integer, sa.ForeignKey("role.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "shift",
        _id(),
        sa.Column("start_date_time", sa.DateTime, nullable=False),
        sa.Column("end_date_time", sa.DateTime, nullable=False),
        sa.Column("date", sa.Date, nullable=False),
        _parent("role_id", "role.id"),
        _parent("employee_id", "employee.id"),
    )


def downgrade():
    for table in ("shift", "employee_role", "role", "lock", "employee", "day_setting", "branch_managers", "area", "branch", "company"):
        op.drop_table(table)
    op.execute("DROP TYPE lockreason")
