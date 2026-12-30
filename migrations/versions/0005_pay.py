"""Monthly salaries and bonuses

Nobody changes: everybody who exists is still paid by the hour, with the same amount.
Going back forgets the salaries and the bonuses.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("employee", sa.Column("pay_type", sa.String, nullable=False, server_default="hourly"))
    op.add_column("employee", sa.Column("monthly_salary", sa.Float))
    op.create_check_constraint("ck_employee_pay_type", "employee", "pay_type IN ('hourly', 'salary')")

    op.create_table(
        "employee_bonus",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("kind", sa.String, nullable=False),
        sa.Column("amount", sa.Float, nullable=False),
        sa.Column("week_days", sa.JSON),
        sa.Column("on_date", sa.Date),
        sa.Column("start_time", sa.Time),
        sa.Column("end_time", sa.Time),
        sa.Column("employee_id", sa.Integer, sa.ForeignKey("employee.id", ondelete="CASCADE"), nullable=False),
        sa.CheckConstraint("kind IN ('per_hour', 'percent', 'per_shift')", name="ck_employee_bonus_kind"),
    )
    op.create_index("ix_employee_bonus_employee_id", "employee_bonus", ["employee_id"])


def downgrade():
    op.drop_table("employee_bonus")
    op.drop_constraint("ck_employee_pay_type", "employee")
    op.drop_column("employee", "monthly_salary")
    op.drop_column("employee", "pay_type")
