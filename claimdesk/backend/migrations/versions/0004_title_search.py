"""title search"""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    # pg_trgm splits text into 3-letter pieces, so ILIKE '%mumbai%' can use an index
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute("CREATE INDEX ix_claims_title_trgm ON claims USING gin (title gin_trgm_ops)")


def downgrade() -> None:
    op.execute("DROP INDEX ix_claims_title_trgm")
    op.execute("DROP EXTENSION pg_trgm")
