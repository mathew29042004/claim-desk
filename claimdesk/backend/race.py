# race demo: 20 approvals hit the API at the same moment, only ₹50,000 is left.
# then the same race without the lock, to show what the lock saves us from.
# run: python race.py (needs docker compose up -d db). uses its own database, claimdesk_race

import json
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from claimdesk.api.main import create_app
from claimdesk.domain.policies import rupees
from claimdesk.seed import seed_demo
from claimdesk.settings import Settings

DB = "claimdesk_race"
PORT = 8799
CLAIMS = 20
AMOUNT = Decimal("10000.00")
LEFT = Decimal("50000.00")
DIVYA, ARJUN = 6, 2


def make_database(settings):
    owner_url = make_url(settings.migration_url.get_secret_value())
    admin = create_engine(owner_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {DB}"))
    admin.dispose()

    owner_url = owner_url.set(database=DB).render_as_string(hide_password=False)
    config = Config("alembic.ini")
    config.attributes["url"] = owner_url
    command.upgrade(config, "head")
    app_url = make_url(settings.database_url.get_secret_value()).set(database=DB)
    return owner_url, app_url.render_as_string(hide_password=False)


def fill_budget_and_claims(owner, password):
    with Session(owner) as session, session.begin():
        seed_demo(session, password)

    # Engineering has only ₹50,000 left this month, and 20 claims of ₹10,000 wait for Arjun
    today = date.today()
    with owner.begin() as connection:
        connection.execute(
            text("""
                INSERT INTO budgets (department_id, year, month, amount, used)
                SELECT id, :year, :month, monthly_budget, monthly_budget - :left
                FROM departments WHERE name = 'Engineering'
            """),
            {"year": today.year, "month": today.month, "left": LEFT},
        )
        for number in range(1, CLAIMS + 1):
            claim_id = connection.scalar(
                text("""
                    INSERT INTO claims (employee_id, title, status, total)
                    VALUES (:employee, :title, 'SUBMITTED', :amount) RETURNING id
                """),
                {"employee": DIVYA, "title": f"Client visit {number}", "amount": AMOUNT},
            )
            connection.execute(
                text("""
                    INSERT INTO expense_lines (claim_id, category, spent_on, description, amount)
                    VALUES (:claim, 'TRAVEL', :today, 'Train tickets', :amount)
                """),
                {"claim": claim_id, "today": today, "amount": AMOUNT},
            )


def engineering_budget(owner):
    with owner.connect() as connection:
        row = connection.execute(
            text("""
                SELECT b.amount, b.used FROM budgets b
                JOIN departments d ON d.id = b.department_id WHERE d.name = 'Engineering'
            """)
        ).one()
    return row.amount, row.used


def call(method, path, body=None, token=None):
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(request, data, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def start_api(settings):
    server = uvicorn.Server(uvicorn.Config(create_app(settings), port=PORT, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.1)
    return server, thread


def race_with_the_lock(settings, owner):
    print(f"\n== 1. the real API: {CLAIMS} approvals of ₹10,000 at the same moment, ₹50,000 left")
    server, thread = start_api(settings)
    password = settings.demo_password.get_secret_value()
    _, login = call("POST", "/auth/login", {"email": "arjun@example.com", "password": password})
    token = login["access_token"]
    _, page = call("GET", "/claims?view=team&status=SUBMITTED&limit=100", token=token)
    claim_ids = [claim["id"] for claim in page["items"]]

    # every thread waits at the barrier, then they all send their request together
    start_line = threading.Barrier(len(claim_ids))

    def approve(claim_id):
        start_line.wait()
        status, body = call("POST", f"/claims/{claim_id}/approve", {}, token)
        return body["status"] if status == 200 else body["error"]["code"]

    with ThreadPoolExecutor(len(claim_ids)) as pool:
        answers = list(pool.map(approve, claim_ids))
    server.should_exit = True
    thread.join()

    amount, used = engineering_budget(owner)
    print(f"   approved:            {answers.count('APPROVED')}")
    print(f"   refused, no budget:  {answers.count('BUDGET_EXCEEDED')}")
    others = len(answers) - answers.count("APPROVED") - answers.count("BUDGET_EXCEEDED")
    print(f"   other answers:       {others}")
    print(f"   budget left:         {rupees(amount - used)}")
    print("   -> the approvals waited for each other at SELECT ... FOR UPDATE")


def race_without_the_lock(owner):
    print(f"\n== 2. the same race without the lock: read, check, write, {CLAIMS} at once")
    # back to ₹50,000 left. this database has only one budget row, Engineering's
    amount, _ = engineering_budget(owner)
    with owner.begin() as connection:
        connection.execute(text("UPDATE budgets SET used = :used"), {"used": amount - LEFT})

    start_line = threading.Barrier(CLAIMS)

    def approve_without_lock(number):
        with owner.begin() as connection:
            start_line.wait()
            used = connection.scalar(text("SELECT used FROM budgets"))  # no FOR UPDATE
            if used + AMOUNT > amount:
                return "BUDGET_EXCEEDED"
            connection.execute(text("UPDATE budgets SET used = :used"), {"used": used + AMOUNT})
            return "APPROVED"

    with ThreadPoolExecutor(CLAIMS) as pool:
        answers = list(pool.map(approve_without_lock, range(CLAIMS)))

    _, used = engineering_budget(owner)
    approved = answers.count("APPROVED")
    booked = used - (amount - LEFT)
    print(f"   approved:            {approved}  ({rupees(approved * AMOUNT)} given out)")
    print(f"   refused, no budget:  {answers.count('BUDGET_EXCEEDED')}")
    print(f"   budget left:         {rupees(amount - used)}")
    print(f"   used, in the books:  {rupees(booked)}")
    print("   -> everyone read the same 'used', so each write wiped out the others (lost update)")


def main():
    settings = Settings()
    owner_url, app_url = make_database(settings)
    owner = create_engine(owner_url, pool_size=CLAIMS)
    fill_budget_and_claims(owner, settings.demo_password.get_secret_value())

    race_settings = Settings(
        database_url=app_url,
        log_level="WARNING",
        receipts_dir=tempfile.mkdtemp(),
    )
    race_with_the_lock(race_settings, owner)
    race_without_the_lock(owner)

    owner.dispose()
    admin_url = make_url(settings.migration_url.get_secret_value())
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE {DB} WITH (FORCE)"))
    admin.dispose()


if __name__ == "__main__":
    main()
