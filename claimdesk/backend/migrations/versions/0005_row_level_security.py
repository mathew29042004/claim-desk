"""row level security"""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    # the API says who is asking with set_config('app.user_id', ...) in each transaction.
    # no user set = no claims at all
    op.execute("""
        CREATE FUNCTION app_user_id() RETURNS bigint LANGUAGE sql STABLE AS $$
            SELECT nullif(current_setting('app.user_id', true), '')::bigint
        $$
    """)

    # the same rule as the API: the owner, their manager, or finance
    visible = """
        employee_id = app_user_id()
        OR employee_id IN (SELECT id FROM employees WHERE manager_id = app_user_id())
        OR EXISTS (SELECT 1 FROM employees WHERE id = app_user_id() AND role = 'FINANCE')
    """
    op.execute("ALTER TABLE claims ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY claims_read ON claims FOR SELECT USING ({visible})")
    op.execute(f"CREATE POLICY claims_change ON claims FOR UPDATE USING ({visible})")
    # you can only make a claim for yourself
    op.execute(
        "CREATE POLICY claims_add ON claims FOR INSERT WITH CHECK (employee_id = app_user_id())"
    )

    # lines and receipts follow their claim. the subquery on claims uses the policies above
    op.execute("ALTER TABLE expense_lines ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY lines_of_visible_claims ON expense_lines
        USING (EXISTS (SELECT 1 FROM claims c WHERE c.id = claim_id))
    """)
    op.execute("ALTER TABLE receipts ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY receipts_of_visible_lines ON receipts
        USING (EXISTS (SELECT 1 FROM expense_lines l WHERE l.id = line_id))
    """)


def downgrade() -> None:
    op.execute("DROP POLICY receipts_of_visible_lines ON receipts")
    op.execute("ALTER TABLE receipts DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY lines_of_visible_claims ON expense_lines")
    op.execute("ALTER TABLE expense_lines DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY claims_add ON claims")
    op.execute("DROP POLICY claims_change ON claims")
    op.execute("DROP POLICY claims_read ON claims")
    op.execute("ALTER TABLE claims DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION app_user_id")
