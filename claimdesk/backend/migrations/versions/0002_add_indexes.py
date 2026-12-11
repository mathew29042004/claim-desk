"""add indexes"""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    # my claims and the team's claims, newest first
    op.execute("""
        CREATE INDEX ix_claims_employee ON claims (employee_id, created_at DESC, id DESC)
    """)
    # manager's queue: only the submitted claims, a small part of the table
    op.execute("""
        CREATE INDEX ix_claims_submitted ON claims (employee_id, created_at DESC, id DESC)
        WHERE status = 'SUBMITTED'
    """)
    # finance queues: waiting for the finance approval or for the payment
    op.execute("""
        CREATE INDEX ix_claims_finance ON claims (status, created_at DESC, id DESC)
        WHERE status IN ('MANAGER_APPROVED', 'APPROVED')
    """)


def downgrade() -> None:
    op.execute("DROP INDEX ix_claims_finance")
    op.execute("DROP INDEX ix_claims_submitted")
    op.execute("DROP INDEX ix_claims_employee")
