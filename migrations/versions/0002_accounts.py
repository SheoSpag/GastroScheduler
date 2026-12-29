"""Accounts with roles instead of branch managers, closed days and indexes

The old managers are kept, but disabled: anyone could register one for any branch, so the owner
decides which ones to enable. Going back deletes the owners, which the old table cannot hold.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

INDEXES = {
    "ix_account_company_id": ("account", ["company_id"]),
    "ix_account_branch_id": ("account", ["branch_id"]),
    "ix_branch_company_id": ("branch", ["company_id"]),
    "ix_area_branch_id": ("area", ["branch_id"]),
    "ix_employee_branch_id": ("employee", ["branch_id"]),
    "ix_role_area_id": ("role", ["area_id"]),
    "ix_employee_role_role_id": ("employee_role", ["role_id"]),
    "ix_shift_role_id": ("shift", ["role_id"]),
    "ix_shift_date": ("shift", ["date"]),
    "ix_shift_employee_id_date": ("shift", ["employee_id", "date"]),
}


def upgrade():
    repeated = op.get_bind().execute(sa.text(
        "SELECT string_agg(id::text, ', ' ORDER BY id) FROM branch_managers GROUP BY lower(btrim(email)) HAVING count(*) > 1"
    )).scalars().all()
    if repeated:
        raise RuntimeError("These rows of branch_managers have the same email except for its capital letters, leave only one of each: " + "; ".join(repeated))

    op.add_column("day_setting", sa.Column("is_closed", sa.Boolean, nullable=False, server_default=sa.false()))
    op.create_unique_constraint("branch_id_company_id_key", "branch", ["id", "company_id"])

    op.rename_table("branch_managers", "account")
    op.execute("ALTER SEQUENCE branch_managers_id_seq RENAME TO account_id_seq")
    op.execute("ALTER TABLE account RENAME CONSTRAINT branch_managers_pkey TO account_pkey")
    op.execute("ALTER INDEX ix_branch_managers_email RENAME TO ix_account_email")
    op.drop_constraint("branch_managers_branch_id_fkey", "account", type_="foreignkey")

    op.add_column("account", sa.Column("role", sa.String, nullable=False, server_default="manager"))
    op.add_column("account", sa.Column("company_id", sa.Integer))
    op.add_column("account", sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("account", sa.Column("must_change_password", sa.Boolean, nullable=False, server_default=sa.true()))
    op.add_column("account", sa.Column("token_version", sa.Integer, nullable=False, server_default="0"))
    op.execute(
        "UPDATE account SET email = lower(btrim(email)), is_verified = coalesce(is_verified, false), "
        "company_id = branch.company_id FROM branch WHERE branch.id = account.branch_id"
    )
    # Those values were only for the rows that already existed.
    op.alter_column("account", "role", server_default=None)
    op.alter_column("account", "is_active", server_default=sa.true())
    op.alter_column("account", "must_change_password", server_default=sa.false())
    op.alter_column("account", "is_verified", nullable=False, server_default=sa.false())
    op.alter_column("account", "company_id", nullable=False)
    op.alter_column("account", "branch_id", nullable=True)

    op.create_foreign_key("account_company_id_fkey", "account", "company", ["company_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key("account_branch_id_fkey", "account", "branch", ["branch_id", "company_id"], ["id", "company_id"], ondelete="CASCADE")
    op.create_check_constraint(
        "account_role_check", "account",
        "(role = 'owner' AND branch_id IS NULL) OR (role = 'manager' AND branch_id IS NOT NULL)",
    )
    op.create_check_constraint("account_email_check", "account", "email = lower(email)")

    for name, (table, columns) in INDEXES.items():
        op.create_index(name, table, columns)


def downgrade():
    for name, (table, _) in INDEXES.items():
        op.drop_index(name, table)

    op.execute("DELETE FROM account WHERE role = 'owner'")
    for name in ("account_email_check", "account_role_check"):
        op.drop_constraint(name, "account", type_="check")
    for name in ("account_branch_id_fkey", "account_company_id_fkey"):
        op.drop_constraint(name, "account", type_="foreignkey")
    for column in ("token_version", "must_change_password", "is_active", "company_id", "role"):
        op.drop_column("account", column)
    op.alter_column("account", "branch_id", nullable=False)
    op.alter_column("account", "is_verified", nullable=True, server_default=None)

    op.execute("ALTER INDEX ix_account_email RENAME TO ix_branch_managers_email")
    op.execute("ALTER TABLE account RENAME CONSTRAINT account_pkey TO branch_managers_pkey")
    op.execute("ALTER SEQUENCE account_id_seq RENAME TO branch_managers_id_seq")
    op.rename_table("account", "branch_managers")
    op.create_foreign_key("branch_managers_branch_id_fkey", "branch_managers", "branch", ["branch_id"], ["id"])

    op.drop_constraint("branch_id_company_id_key", "branch", type_="unique")
    op.drop_column("day_setting", "is_closed")
