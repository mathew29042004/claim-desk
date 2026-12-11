import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import DatabaseError, DBAPIError, IntegrityError, OperationalError

from claimdesk.api.stream import Broker
from claimdesk.db import models as db
from claimdesk.db.listener import Listener
from claimdesk.db.outbox import MAX_ATTEMPTS, OutboxWorker
from claimdesk.db.repository import SqlRepository
from claimdesk.domain.exceptions import (
    BudgetExceededError,
    ClaimDeskError,
    DuplicateReceiptError,
    InvalidTransitionError,
    StaleClaimError,
)
from claimdesk.domain.notifications import EmailNotifier, Notifier
from claimdesk.domain.policies import all_policies
from claimdesk.domain.repository import MemoryFiles
from claimdesk.domain.service import ClaimService

SURESH, ARJUN, MEENA, LAKSHMI, FARHAN, DIVYA, KARTHIK, PRIYA = range(1, 9)
TODAY = date(2026, 6, 15)
FILES = MemoryFiles()


def make_service(repo):
    return ClaimService(repo, all_policies(), repo.add_to_outbox, FILES, lambda: TODAY)


@contextmanager
def as_user(sessions, user_id):
    # row-level security: the database only shows the claims this person may see
    with sessions(info={"user_id": user_id}) as session, session.begin():
        yield session


def new_claim(sessions, *amounts, category="OFFICE", employee=DIVYA, submit=True):
    lines = []
    for amount in amounts or ["1000"]:
        lines.append(
            {"category": category, "amount": amount, "description": "Things", "spent_on": TODAY}
        )
    with as_user(sessions, employee) as session:
        repo = SqlRepository(session)
        service = make_service(repo)
        claim = service.create(employee, "Work trip", lines)
        for line in claim.lines:
            data = f"%PDF- {claim.id} {line.id}".encode()
            service.add_receipt(claim.id, line.id, employee, "bill.pdf", data)
        if submit:
            service.submit(claim.id, employee)
        return claim.id


def run(sessions, action, user_id):
    with as_user(sessions, user_id) as session:
        return action(make_service(SqlRepository(session)))


def count(sessions, table):
    with sessions() as session:
        return session.scalar(select(func.count()).select_from(table))


def add_claim_row(sessions, **changes):
    values = {"employee_id": DIVYA, "title": "Work trip", "status": "DRAFT", "total": 100}
    values.update(changes)
    with as_user(sessions, values["employee_id"]) as session:
        session.add(db.Claim(**values))


# ---- constraints ----


@pytest.mark.parametrize(
    "changes, constraint",
    [
        ({"title": "ab"}, "ck_claims_title"),
        ({"status": "MAYBE"}, "ck_claims_status"),
        ({"total": -1}, "ck_claims_total"),
        ({"employee_id": 999}, "employee_id_fkey"),
        ({"total": Decimal("12345678901.00")}, "numeric field overflow"),
    ],
)
def test_database_refuses_bad_claims(sessions, seeded, changes, constraint):
    with pytest.raises(DBAPIError) as error:
        add_claim_row(sessions, **changes)
    assert constraint in str(error.value)


def test_money_keeps_exact_paise(sessions, seeded):
    add_claim_row(sessions, total=Decimal("0.10") + Decimal("0.20"))
    with as_user(sessions, DIVYA) as session:
        assert session.scalar(select(db.Claim.total)) == Decimal("0.30")


def test_database_refuses_the_same_receipt_twice(sessions, seeded):
    first = new_claim(sessions, submit=False)
    second = new_claim(sessions, submit=False)
    with (
        pytest.raises(IntegrityError, match="uq_receipts_file"),
        as_user(sessions, DIVYA) as session,
    ):
        # copy the file hash of the first claim's receipt onto the second one
        session.execute(
            text("""
                UPDATE receipts SET sha256 = (
                    SELECT r.sha256 FROM receipts r
                    JOIN expense_lines l ON l.id = r.line_id WHERE l.claim_id = :first)
                WHERE line_id IN (SELECT id FROM expense_lines WHERE claim_id = :second)
            """),
            {"first": first, "second": second},
        )


def test_parallel_uploads_of_the_same_file(sessions, seeded):
    claims = [new_claim(sessions, submit=False) for _ in range(2)]
    barrier = threading.Barrier(2)

    def upload(claim_id):
        try:
            with as_user(sessions, DIVYA) as session:
                repo = SqlRepository(session)
                repo.receipt_exists = lambda *args: barrier.wait(5) and False
                service = make_service(repo)
                line_id = service.repository.get_claim(claim_id).lines[0].id
                service.add_receipt(claim_id, line_id, DIVYA, "a.pdf", b"%PDF- same file")
            return "saved"
        except ClaimDeskError as exc:
            return type(exc)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(upload, claims))
    assert sorted(map(str, results)) == sorted(map(str, ["saved", DuplicateReceiptError]))


def test_every_foreign_key_has_an_index(sessions):
    query = text("""
        SELECT c.conrelid::regclass || '.' || a.attname
        FROM pg_constraint c
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
        WHERE c.contype = 'f' AND NOT EXISTS (
            SELECT 1 FROM pg_index i
            WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1] AND i.indpred IS NULL)
    """)
    with sessions() as session:
        assert session.scalars(query).all() == []


def test_list_does_not_do_n_plus_1_queries(sessions, seeded, app_engine):
    for _ in range(5):
        new_claim(sessions, "100", "200", submit=False)
    queries = []

    def remember(conn, cursor, statement, *args):
        # the set_config for row-level security is not a query for the list
        if "set_config" not in statement:
            queries.append(statement)

    event.listen(app_engine, "before_cursor_execute", remember)
    try:
        with as_user(sessions, DIVYA) as session:
            claims = SqlRepository(session).list_claims([DIVYA], None, 20, None)
            assert len(claims) == 5
            assert len(claims[0].lines) == 2
    finally:
        event.remove(app_engine, "before_cursor_execute", remember)
    # claims, then lines, then receipts
    assert len(queries) == 3


# ---- budget lock ----


def approve_together(sessions, claim_ids, person):
    # each thread reads its claim first, then they all approve at the same moment
    barrier = threading.Barrier(len(claim_ids))

    def approve(claim_id):
        try:
            with as_user(sessions, person) as session:
                repo = SqlRepository(session)
                read = repo.get_claim

                def read_then_wait(wanted_id):
                    claim = read(wanted_id)
                    barrier.wait(timeout=5)
                    return claim

                repo.get_claim = read_then_wait
                make_service(repo).approve(claim_id, person)
            return "approved"
        except ClaimDeskError as exc:
            return type(exc)

    with ThreadPoolExecutor(len(claim_ids)) as pool:
        return list(pool.map(approve, claim_ids))


def set_budget_left(sessions, left):
    with sessions.begin() as session:
        repo = SqlRepository(session)
        repo.get_budget("Engineering", 2026, 6, for_update=True)
        session.execute(text("UPDATE budgets SET used = amount - :left"), {"left": Decimal(left)})


def test_parallel_approvals_cannot_overspend(sessions, seeded):
    first = new_claim(sessions, "4000")
    second = new_claim(sessions, "4000", employee=KARTHIK)
    set_budget_left(sessions, "5000")

    results = approve_together(sessions, [first, second], ARJUN)
    assert sorted(map(str, results)) == sorted(map(str, ["approved", BudgetExceededError]))
    with sessions() as session:
        assert session.scalar(select(db.Budget.used)) == Decimal("199000.00")


def test_same_claim_approved_twice_at_once(sessions, seeded):
    claim_id = new_claim(sessions, "4000")
    results = approve_together(sessions, [claim_id, claim_id], ARJUN)
    assert sorted(map(str, results)) == sorted(map(str, ["approved", StaleClaimError]))
    with sessions() as session:
        assert session.scalar(select(db.Budget.used)) == Decimal("4000.00")


def test_budget_never_goes_over_in_the_database(sessions, seeded):
    set_budget_left(sessions, "0")
    with pytest.raises(IntegrityError, match="ck_budgets_used"), sessions.begin() as session:
        session.execute(text("UPDATE budgets SET used = used + 1"))


# ---- payments ----


def approved_claim(sessions):
    claim_id = new_claim(sessions)
    run(sessions, lambda service: service.approve(claim_id, ARJUN), ARJUN)
    return claim_id


def test_parallel_payments_pay_once(sessions, seeded):
    claim_id = approved_claim(sessions)
    barrier = threading.Barrier(2)

    def pay(person):
        try:
            with as_user(sessions, person) as session:
                repo = SqlRepository(session)
                read = repo.get_claim

                def read_then_wait(wanted_id):
                    claim = read(wanted_id)
                    barrier.wait(timeout=5)
                    return claim

                repo.get_claim = read_then_wait
                make_service(repo).pay(claim_id, person)
            return "paid"
        except ClaimDeskError as exc:
            return type(exc)

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(pay, [LAKSHMI, FARHAN]))
    assert "paid" in results
    assert results.count("paid") == 1
    assert {InvalidTransitionError, StaleClaimError} & set(results)
    assert count(sessions, db.Payment) == 1


def test_payments_are_append_only_even_for_the_owner(sessions, seeded, migrator_engine):
    claim_id = approved_claim(sessions)
    run(sessions, lambda service: service.pay(claim_id, LAKSHMI), LAKSHMI)
    with pytest.raises(DatabaseError, match="append only"):
        with migrator_engine.begin() as connection:
            connection.execute(text("UPDATE payments SET amount = 1"))
    with pytest.raises(DatabaseError, match="append only"):
        with migrator_engine.begin() as connection:
            connection.execute(text("DELETE FROM payments"))


def test_history_is_append_only(sessions, seeded, migrator_engine):
    claim_id = new_claim(sessions)
    with pytest.raises(DatabaseError, match="append only"):
        with migrator_engine.begin() as connection:
            connection.execute(text("UPDATE claim_history SET note = 'changed'"))
    with pytest.raises(DatabaseError, match="append only"):
        with migrator_engine.begin() as connection:
            connection.execute(
                text("DELETE FROM claim_history WHERE claim_id = :id"), {"id": claim_id}
            )


# ---- row-level security ----


def visible_claims(sessions, user_id=None):
    # user_id None = nobody told the database who is asking
    with as_user(sessions, user_id) as session:
        return session.scalar(select(func.count()).select_from(db.Claim))


def test_database_shows_claims_only_to_the_right_people(sessions, seeded):
    new_claim(sessions)
    assert visible_claims(sessions) == 0
    assert visible_claims(sessions, DIVYA) == 1
    assert visible_claims(sessions, ARJUN) == 1
    assert visible_claims(sessions, LAKSHMI) == 1
    assert visible_claims(sessions, KARTHIK) == 0
    assert visible_claims(sessions, MEENA) == 0
    # lines and receipts follow their claim
    with as_user(sessions, KARTHIK) as session:
        assert session.scalar(select(func.count()).select_from(db.ExpenseLine)) == 0
        assert session.scalar(select(func.count()).select_from(db.Receipt)) == 0


def test_database_stops_changes_to_claims_you_cannot_see(sessions, seeded):
    claim_id = new_claim(sessions, submit=False)
    with as_user(sessions, KARTHIK) as session:
        changed = session.execute(
            text("UPDATE claims SET title = 'Mine now' WHERE id = :id"), {"id": claim_id}
        )
        assert changed.rowcount == 0
    with (
        pytest.raises(DatabaseError, match="row-level security"),
        as_user(sessions, KARTHIK) as session,
    ):
        session.add(db.Claim(employee_id=DIVYA, title="For Divya", status="DRAFT", total=1))


# ---- outbox ----


def test_rolled_back_approval_leaves_no_notification(sessions, seeded):
    claim_id = new_claim(sessions)
    worker = OutboxWorker(sessions, EmailNotifier())
    worker.send_waiting()
    before = count(sessions, db.Notification)

    with pytest.raises(RuntimeError), as_user(sessions, ARJUN) as session:
        make_service(SqlRepository(session)).approve(claim_id, ARJUN)
        session.flush()
        raise RuntimeError("something broke before commit")

    assert worker.send_waiting() == 0
    assert count(sessions, db.Notification) == before
    with as_user(sessions, DIVYA) as session:
        assert session.get(db.Claim, claim_id).status == "SUBMITTED"


def test_two_workers_never_send_the_same_row(sessions, seeded):
    for _ in range(5):
        new_claim(sessions)
    workers = [OutboxWorker(sessions, EmailNotifier()) for _ in range(2)]
    with ThreadPoolExecutor(2) as pool:
        sent = list(pool.map(lambda worker: worker.send_waiting(), workers))
    assert sum(sent) == 10
    assert count(sessions, db.Notification) == 10


def test_failed_email_is_tried_again_then_given_up(sessions, seeded):
    class BrokenEmail(Notifier):
        async def send(self, notification):
            raise RuntimeError("mail server down")

    new_claim(sessions)
    worker = OutboxWorker(sessions, BrokenEmail())
    for _ in range(MAX_ATTEMPTS):
        worker.send_waiting()
    with sessions() as session:
        assert set(session.scalars(select(db.Outbox.status))) == {"FAILED"}
    assert count(sessions, db.Notification) == 0


def test_new_notification_reaches_the_stream(sessions, seeded, urls):
    async def go():
        broker = Broker()
        queue = broker.subscribe(ARJUN)
        listener = Listener(urls[0], broker)
        listener.start(asyncio.get_running_loop())
        await asyncio.sleep(0.5)

        def submit():
            new_claim(sessions)
            OutboxWorker(sessions, EmailNotifier()).send_waiting()

        await asyncio.to_thread(submit)
        data = await asyncio.wait_for(queue.get(), 5)
        await asyncio.to_thread(listener.stop)
        return data

    data = asyncio.run(go())
    assert data["event"] == "SUBMITTED"
    assert "Divya Sharma" in data["message"]
    assert "recipient_id" not in data


# ---- security ----


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE extra (id int)",
        "DROP TABLE claims",
        "ALTER TABLE claims ADD COLUMN extra int",
        "DELETE FROM claims",
        "DELETE FROM budgets",
        "UPDATE payments SET amount = 1",
    ],
)
def test_app_role_cannot(sessions, statement):
    with pytest.raises(DatabaseError, match="permission denied|must be owner"):
        with sessions.begin() as session:
            session.execute(text(statement))


def test_timeouts_are_set_for_the_app_role(sessions):
    with sessions() as session:
        assert session.scalar(text("SHOW statement_timeout")) == "4s"
        assert session.scalar(text("SHOW lock_timeout")) == "3s"


def test_lock_timeout_stops_waiting(sessions, seeded):
    with sessions.begin() as holder:
        SqlRepository(holder).get_budget("Engineering", 2026, 6, for_update=True)
        start = time.perf_counter()
        with pytest.raises(OperationalError), sessions.begin() as session:
            SqlRepository(session).get_budget("Engineering", 2026, 6, for_update=True)
        assert time.perf_counter() - start < 5
