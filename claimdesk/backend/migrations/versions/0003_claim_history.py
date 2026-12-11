"""claim history"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.create_table(
        "claim_history",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("claim_id", sa.BigInteger(), sa.ForeignKey("claims.id"), nullable=False),
        sa.Column("actor_id", sa.BigInteger(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "action IN ('CREATED', 'SUBMITTED', 'MANAGER_APPROVED', 'APPROVED', "
            "'RETURNED', 'REJECTED', 'PAID')",
            name="ck_claim_history_action",
        ),
    )
    op.create_index("ix_claim_history_claim_id", "claim_history", ["claim_id"])
    op.create_index("ix_claim_history_actor_id", "claim_history", ["actor_id"])

    # history is never changed, same trigger as payments
    op.execute(
        "CREATE TRIGGER append_only BEFORE UPDATE OR DELETE ON claim_history "
        "FOR EACH ROW EXECUTE FUNCTION refuse_change()"
    )
    op.execute("GRANT SELECT, INSERT ON claim_history TO claim_api")


def downgrade() -> None:
    op.drop_table("claim_history")
