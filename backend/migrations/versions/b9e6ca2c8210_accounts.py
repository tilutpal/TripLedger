"""Account controls and revocable membership without breaking the expense ledger."""

import sqlalchemy as sa
from alembic import op

revision = "b9e6ca2c8210"
down_revision = "29c21fc17bb1"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users", sa.Column("verified", sa.Boolean(), nullable=False, server_default="0")
    )
    op.add_column(
        "users", sa.Column("closed", sa.Boolean(), nullable=False, server_default="0")
    )
    op.add_column(
        "members", sa.Column("active", sa.Boolean(), nullable=False, server_default="1")
    )
    op.add_column("invitations", sa.Column("recipient", sa.String(64)))
    op.create_table(
        "account_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created", sa.DateTime(), nullable=False),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("digest", sa.String(64), unique=True, nullable=False),
        sa.Column("expires", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "kind"),
    )


def downgrade():
    # Do not restore access to removed users by silently dropping access flags.
    if not op.get_context().as_sql:
        conn = op.get_bind()
        if conn.scalar(
            sa.text("SELECT count(*) FROM members WHERE NOT active")
        ) or conn.scalar(sa.text("SELECT count(*) FROM users WHERE closed")):
            raise RuntimeError(
                "Inactive records exist. Restore the pre-upgrade backup instead."
            )
    op.drop_table("account_tokens")
    op.drop_column("invitations", "recipient")
    op.drop_column("members", "active")
    op.drop_column("users", "closed")
    op.drop_column("users", "verified")
