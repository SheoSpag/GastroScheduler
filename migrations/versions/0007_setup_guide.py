"""The guide that sets up a branch, what its assistant costs, and who still has to see the tour of the app

Nobody who already has an account sees the tour appear. Going back forgets the drafts that nobody confirmed:
what was confirmed is in the areas, the roles and the hours like anything else.

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "setup_guide",
        sa.Column("branch_id", sa.Integer, sa.ForeignKey("branch.id", ondelete="CASCADE"), primary_key=True, autoincrement=False),
        sa.Column("status", sa.String, nullable=False, server_default="open"),
        sa.Column("step", sa.String),
        sa.Column("draft", sa.JSON, nullable=False),
        sa.Column("messages", sa.JSON, nullable=False),
        sa.Column("message_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("version", sa.Integer, nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.CheckConstraint("status IN ('open', 'skipped', 'done')", name="ck_setup_guide_status"),
    )
    op.create_table(
        "assistant_usage",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("company.id", ondelete="SET NULL")),
        sa.Column("model", sa.String, nullable=False),
        sa.Column("input_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("cost", sa.BigInteger, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_assistant_usage_company_id", "assistant_usage", ["company_id"])
    op.create_index("ix_assistant_usage_created_at", "assistant_usage", ["created_at"])
    op.add_column("account", sa.Column("tour_pending", sa.Boolean, nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("account", "tour_pending")
    op.drop_table("assistant_usage")
    op.drop_table("setup_guide")
