# measures the queries in docs/PERF.md on 200,000 claims. run: python perf.py
# uses its own database, claimdesk_perf, and drops it at the end

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from claimdesk.settings import Settings

DB = "claimdesk_perf"

SEED = [
    """INSERT INTO departments (name, monthly_budget)
       VALUES ('Engineering', 200000), ('Sales', 150000), ('Finance', 50000)""",
    """INSERT INTO employees (department_id, name, email, role)
       SELECT 1 + n % 2, 'Manager ' || n, 'm' || n || '@perf.dev', 'MANAGER'
       FROM generate_series(1, 100) n""",
    """INSERT INTO employees (department_id, manager_id, name, email, role)
       SELECT 1 + n % 2, 1 + n % 100, 'Person ' || n, 'e' || n || '@perf.dev', 'EMPLOYEE'
       FROM generate_series(1, 4900) n""",
    # employee 101 has a long history, 2,000 paid claims
    """INSERT INTO claims (employee_id, title, status, total, created_at)
       SELECT 101, 'Old claim ' || n, 'PAID', 1500, timestamptz '2020-01-01' + n * interval '1 day'
       FROM generate_series(1, 2000) n""",
    # everyone else, 198,000 claims. most are paid, a few are waiting for someone
    """INSERT INTO claims (employee_id, title, status, total, created_at)
       SELECT 102 + n % 4899,
           (ARRAY['Client visit', 'Team lunch', 'Hotel stay', 'Train tickets', 'Office chairs',
                  'Cab rides'])[1 + n % 6] || ' ' ||
           (ARRAY['Chennai', 'Mumbai', 'Delhi', 'Bengaluru', 'Pune', 'Kochi', 'Hyderabad',
                  'Kolkata'])[1 + (n / 6) % 8] || ' ' || n,
           CASE WHEN n % 100 < 2 THEN 'SUBMITTED'
                WHEN n % 100 = 2 THEN 'MANAGER_APPROVED'
                WHEN n % 100 = 3 THEN 'APPROVED'
                WHEN n % 100 = 4 THEN 'DRAFT'
                ELSE 'PAID' END,
           500 + n % 30000, timestamptz '2024-01-01' + n * interval '5 minutes'
       FROM generate_series(1, 198000) n""",
    "ANALYZE",
]

QUERIES = {
    "My claims": """
        SELECT * FROM claims WHERE employee_id = 2500
        ORDER BY created_at DESC, id DESC LIMIT 20""",
    "Manager's queue": """
        SELECT * FROM claims
        WHERE status = 'SUBMITTED'
          AND employee_id IN (SELECT id FROM employees WHERE manager_id = 7)
        ORDER BY created_at DESC, id DESC LIMIT 20""",
    "Finance queue": """
        SELECT * FROM claims WHERE status = 'MANAGER_APPROVED'
        ORDER BY created_at DESC, id DESC LIMIT 20""",
    # finance searching all claims: one claim, then a word in 1 of 8 titles
    "Search, rare": """
        SELECT * FROM claims WHERE employee_id <> 4 AND title ILIKE '%mumbai 12345%'
        ORDER BY created_at DESC, id DESC LIMIT 20""",
    "Search, common": """
        SELECT * FROM claims WHERE employee_id <> 4 AND title ILIKE '%mumbai%'
        ORDER BY created_at DESC, id DESC LIMIT 20""",
}

PAGING = {
    "OFFSET": """
        SELECT * FROM claims WHERE employee_id = 101
        ORDER BY created_at DESC, id DESC LIMIT 20 OFFSET 1900""",
    "Keyset": """
        SELECT * FROM claims
        WHERE employee_id = 101 AND (created_at, id) < (timestamptz '2020-04-11', 101)
        ORDER BY created_at DESC, id DESC LIMIT 20""",
}


def show_plans(connection, title, queries):
    for name, query in queries.items():
        print(f"\n## {title}: {name}")
        connection.execute(text(query)).all()  # warm the cache
        for row in connection.execute(text("EXPLAIN (ANALYZE, BUFFERS) " + query)):
            print(row[0])


def main():
    url = make_url(Settings().migration_url.get_secret_value())
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {DB}"))

    perf_url = url.set(database=DB).render_as_string(hide_password=False)
    config = Config("alembic.ini")
    config.attributes["url"] = perf_url
    engine = create_engine(perf_url)

    command.upgrade(config, "0001")
    with engine.begin() as connection:
        for statement in SEED:
            connection.execute(text(statement))
        print("claims:", connection.scalar(text("SELECT count(*) FROM claims")))
        for status in ("SUBMITTED", "MANAGER_APPROVED"):
            query = text("SELECT count(*) FROM claims WHERE status = :status")
            print(f"{status}:", connection.scalar(query, {"status": status}))
        show_plans(connection, "before", QUERIES)

    command.upgrade(config, "head")
    with engine.begin() as connection:
        connection.execute(text("ANALYZE"))
        show_plans(connection, "after", QUERIES)
        show_plans(connection, "paging", PAGING)

    engine.dispose()
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE {DB}"))
    admin.dispose()


if __name__ == "__main__":
    main()
