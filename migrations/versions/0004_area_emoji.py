"""The emoji that somebody chose for an area

Nothing that exists changes: without one, the application takes it from the name of the area.
Going back forgets the ones chosen by hand.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("area", sa.Column("emoji", sa.String))


def downgrade():
    op.drop_column("area", "emoji")
