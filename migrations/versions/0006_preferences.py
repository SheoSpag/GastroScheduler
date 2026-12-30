"""What each person prefers, and the roles of management

Nobody has a preference until somebody writes it, and no role is of management until it is marked.
Going back forgets both.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("role", sa.Column("is_management", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("employee", sa.Column("preferred_role_id", sa.Integer, sa.ForeignKey("role.id", ondelete="SET NULL")))
    op.add_column("employee", sa.Column("preferred_days", sa.JSON))
    op.add_column("employee", sa.Column("preferred_band", sa.String))
    op.add_column("employee", sa.Column("management_mode", sa.String, nullable=False, server_default="preferred"))
    op.create_index("ix_employee_preferred_role_id", "employee", ["preferred_role_id"])
    op.create_check_constraint("ck_employee_preferred_band", "employee", "preferred_band IN ('morning', 'evening')")
    op.create_check_constraint("ck_employee_management_mode", "employee", "management_mode IN ('preferred', 'only', 'any')")


def downgrade():
    op.drop_constraint("ck_employee_management_mode", "employee")
    op.drop_constraint("ck_employee_preferred_band", "employee")
    op.drop_index("ix_employee_preferred_role_id", "employee")
    for column in ("management_mode", "preferred_band", "preferred_days", "preferred_role_id"):
        op.drop_column("employee", column)
    op.drop_column("role", "is_management")
