from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import delete, event, func, or_, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from claimdesk.db import models as db
from claimdesk.db.cursors import read_claim_cursor, read_notification_cursor
from claimdesk.domain.exceptions import (
    DuplicateReceiptError,
    InvalidTransitionError,
    StaleClaimError,
)
from claimdesk.domain.models import (
    Claim,
    Employee,
    ExpenseLine,
    HistoryStep,
    Notification,
    Receipt,
    Role,
    User,
)
from claimdesk.domain.policies import Budget
from claimdesk.domain.repository import ClaimRepository


def to_employee(row: db.Employee) -> Employee:
    return Employee(
        id=row.id,
        name=row.name,
        email=row.email,
        department=row.department.name,
        role=row.role,
        manager_id=row.manager_id,
    )


def to_receipt(row: db.Receipt | None) -> Receipt | None:
    if row is None:
        return None
    return Receipt(
        file_name=row.file_name,
        content_type=row.content_type,
        size=row.size,
        sha256=row.sha256,
        stored_name=row.stored_name,
    )


def to_claim(row: db.Claim) -> Claim:
    lines = []
    for line in row.lines:
        lines.append(
            ExpenseLine(
                id=line.id,
                category=line.category,
                spent_on=line.spent_on,
                description=line.description,
                amount=line.amount,
                receipt=to_receipt(line.receipt),
            )
        )
    return Claim(
        id=row.id,
        employee_id=row.employee_id,
        title=row.title,
        lines=lines,
        status=row.status,
        note=row.note,
        version=row.version,
        created_at=row.created_at,
    )


def to_notification(row: db.Notification) -> Notification:
    return Notification(
        id=row.id,
        recipient_id=row.recipient_id,
        event=row.event,
        message=row.payload["message"],
        claim_id=row.payload["claim_id"],
        read=row.read_at is not None,
        created_at=row.created_at,
    )


@event.listens_for(Session, "after_begin")
def tell_database_the_user(session, transaction, connection):
    # row-level security reads app.user_id. "true" = only for this transaction,
    # so a pooled connection never keeps the last person's id
    user_id = session.info.get("user_id")
    if user_id is not None:
        connection.execute(
            text("SELECT set_config('app.user_id', :id, true)"), {"id": str(user_id)}
        )


class SqlRepository(ClaimRepository):
    def __init__(self, session: Session):
        self.session = session

    def set_user(self, user_id):
        # for the transaction that is open now, the listener above does the next ones
        self.session.info["user_id"] = user_id
        self.session.execute(
            text("SELECT set_config('app.user_id', :id, true)"), {"id": str(user_id)}
        )

    def transaction(self):
        # close the read that loaded the user first, then start a new transaction
        self.session.rollback()
        return self.session.begin()

    # ---- employees / users ----

    def get_employee(self, employee_id):
        query = self._employees().where(db.Employee.id == employee_id)
        row = self.session.scalar(query)
        return to_employee(row) if row else None

    def get_employees(self, ids):
        query = self._employees().where(db.Employee.id.in_(ids))
        return {row.id: to_employee(row) for row in self.session.scalars(query)}

    def get_team(self, manager_id):
        query = self._employees().where(db.Employee.manager_id == manager_id)
        return [to_employee(row) for row in self.session.scalars(query)]

    def get_finance_ids(self):
        query = select(db.Employee.id).where(db.Employee.role == Role.FINANCE.value)
        return list(self.session.scalars(query.order_by(db.Employee.id)))

    def get_user(self, email):
        query = select(db.User).where(db.User.email == email.lower())
        row = self.session.scalar(query.with_for_update())
        if row is None:
            return None
        return User(
            employee_id=row.employee_id,
            email=row.email,
            password_hash=row.password_hash,
            failed_logins=row.failed_logins,
            locked_until=row.locked_until,
        )

    def save_user(self, user):
        row = self.session.scalar(select(db.User).where(db.User.employee_id == user.employee_id))
        row.failed_logins = user.failed_logins
        row.locked_until = user.locked_until

    # ---- claims ----

    def add_claim(self, claim):
        row = db.Claim(
            employee_id=claim.employee_id,
            title=claim.title,
            status=claim.status.value,
            total=claim.total,
        )
        self.session.add(row)
        self.session.flush()
        claim.id = row.id
        self._add_new_lines(claim)
        return claim

    def get_claim(self, claim_id):
        row = self.session.scalar(self._claims().where(db.Claim.id == claim_id))
        return to_claim(row) if row else None

    def save_claim(self, claim):
        # only update when nobody changed it since we read it
        result = self.session.execute(
            update(db.Claim)
            .where(db.Claim.id == claim.id, db.Claim.version == claim.version)
            .values(
                title=claim.title,
                status=claim.status.value,
                note=claim.note,
                total=claim.total,
                version=db.Claim.version + 1,
            )
        )
        if result.rowcount == 0:
            raise StaleClaimError()
        claim.version += 1
        self._save_lines(claim)
        return claim

    def _save_lines(self, claim):
        kept = [line.id for line in claim.lines if line.id]
        self.session.execute(
            delete(db.ExpenseLine).where(
                db.ExpenseLine.claim_id == claim.id, db.ExpenseLine.id.not_in(kept)
            )
        )
        for line in claim.lines:
            if line.id:
                self.session.execute(
                    update(db.ExpenseLine)
                    .where(db.ExpenseLine.id == line.id, db.ExpenseLine.claim_id == claim.id)
                    .values(
                        category=line.category.value,
                        spent_on=line.spent_on,
                        description=line.description,
                        amount=line.amount,
                    )
                )
        self._add_new_lines(claim)

    def _add_new_lines(self, claim):
        for line in claim.lines:
            if line.id:
                continue
            row = db.ExpenseLine(
                claim_id=claim.id,
                category=line.category.value,
                spent_on=line.spent_on,
                description=line.description,
                amount=line.amount,
            )
            self.session.add(row)
            self.session.flush()
            line.id = row.id

    def list_claims(self, employee_ids, status, limit, cursor, skip_employee=None, search=None):
        query = self._claims()
        if search:
            # ilike and not icontains, icontains adds lower() and then the trigram index
            # isn't used. % and _ typed by the user are plain characters, not wildcards
            words = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            query = query.where(db.Claim.title.ilike(f"%{words}%", escape="\\"))
        if employee_ids is not None:
            query = query.where(db.Claim.employee_id.in_(employee_ids))
        if skip_employee is not None:
            query = query.where(db.Claim.employee_id != skip_employee)
        if status is not None:
            query = query.where(db.Claim.status == status.value)
        if cursor:
            position = tuple_(db.Claim.created_at, db.Claim.id)
            query = query.where(position < read_claim_cursor(cursor))
        query = query.order_by(db.Claim.created_at.desc(), db.Claim.id.desc()).limit(limit)
        return [to_claim(row) for row in self.session.scalars(query)]

    # ---- receipts ----

    def receipt_exists(self, employee_id, sha256):
        query = select(db.Receipt.id).where(
            db.Receipt.employee_id == employee_id, db.Receipt.sha256 == sha256
        )
        return self.session.scalar(query) is not None

    def add_receipt(self, line_id, employee_id, receipt):
        # a new receipt replaces the old one of the line
        self.session.execute(delete(db.Receipt).where(db.Receipt.line_id == line_id))
        row = db.Receipt(
            line_id=line_id,
            employee_id=employee_id,
            sha256=receipt.sha256,
            file_name=receipt.file_name,
            content_type=receipt.content_type,
            size=receipt.size,
            stored_name=receipt.stored_name,
        )
        self.session.add(row)
        try:
            self.session.flush()
        except IntegrityError as exc:
            # two uploads of the same file at the same time, the db stops the second
            if exc.orig.diag.constraint_name == "uq_receipts_file":
                raise DuplicateReceiptError("this receipt was already uploaded") from exc
            raise

    # ---- budgets ----

    def get_budget(self, department, year, month, for_update=False):
        dept = self._department(department)
        if for_update:
            self._create_budget(dept, year, month)
        row = self._budget_row(dept.id, year, month, for_update)
        if row is None:
            return Budget(department, year, month, dept.monthly_budget)
        return Budget(department, year, month, row.amount, row.used)

    def save_budget(self, budget, claim):
        dept = self._department(budget.department)
        row = self._budget_row(dept.id, budget.year, budget.month)
        row.used = budget.used

    def get_budgets(self, year, month):
        budgets = []
        for dept in self.session.scalars(select(db.Department).order_by(db.Department.name)):
            row = self._budget_row(dept.id, year, month)
            if row is None:
                budgets.append(Budget(dept.name, year, month, dept.monthly_budget))
            else:
                budgets.append(Budget(dept.name, year, month, row.amount, row.used))
        return budgets

    def _department(self, name):
        return self.session.scalars(select(db.Department).where(db.Department.name == name)).one()

    def _budget_row(self, department_id, year, month, for_update=False):
        query = select(db.Budget).where(
            db.Budget.department_id == department_id,
            db.Budget.year == year,
            db.Budget.month == month,
        )
        if for_update:
            # populate_existing re-reads the row once we get the lock
            query = query.with_for_update().execution_options(populate_existing=True)
        return self.session.scalar(query)

    def _create_budget(self, dept, year, month):
        query = insert(db.Budget).values(
            department_id=dept.id,
            year=year,
            month=month,
            amount=dept.monthly_budget,
            used=Decimal(0),
        )
        # does nothing if this month's row is already there
        self.session.execute(query.on_conflict_do_nothing())

    # ---- payments ----

    def add_payment(self, claim, finance_id, idempotency_key):
        row = db.Payment(
            claim_id=claim.id,
            amount=claim.total,
            paid_by=finance_id,
            idempotency_key=idempotency_key,
        )
        self.session.add(row)
        try:
            self.session.flush()
        except IntegrityError as exc:
            # someone paid it a moment ago
            raise InvalidTransitionError("the claim is already paid") from exc

    def find_payment(self, finance_id, idempotency_key):
        query = select(db.Payment.claim_id).where(
            db.Payment.paid_by == finance_id, db.Payment.idempotency_key == idempotency_key
        )
        return self.session.scalar(query)

    # ---- history ----

    def add_history(self, claim_id, step):
        row = db.ClaimHistory(
            claim_id=claim_id, actor_id=step.actor_id, action=step.action, note=step.note
        )
        self.session.add(row)

    def get_history(self, claim_id):
        query = (
            select(db.ClaimHistory)
            .where(db.ClaimHistory.claim_id == claim_id)
            .order_by(db.ClaimHistory.id)
        )
        steps = []
        for row in self.session.scalars(query):
            step = HistoryStep(
                action=row.action, actor_id=row.actor_id, note=row.note, at=row.created_at
            )
            steps.append(step)
        return steps

    # ---- notifications ----

    def add_to_outbox(self, notifications):
        for item in notifications:
            row = db.Outbox(
                recipient_id=item.recipient_id,
                event=item.event.value,
                payload={"message": item.message, "claim_id": item.claim_id},
            )
            self.session.add(row)

    def list_notifications(self, recipient_id, unread_only, limit, cursor):
        is_read = db.Notification.read_at.is_not(None)
        query = select(db.Notification).where(db.Notification.recipient_id == recipient_id)
        if unread_only:
            query = query.where(db.Notification.read_at.is_(None))
        if cursor:
            read, last_id = read_notification_cursor(cursor)
            if read:
                query = query.where(is_read, db.Notification.id < last_id)
            else:
                query = query.where(or_(is_read, db.Notification.id < last_id))
        query = query.order_by(is_read, db.Notification.id.desc()).limit(limit)
        return [to_notification(row) for row in self.session.scalars(query)]

    def mark_read(self, notification_id, recipient_id):
        row = self.session.scalar(
            select(db.Notification).where(
                db.Notification.id == notification_id,
                db.Notification.recipient_id == recipient_id,
            )
        )
        if row is None:
            return None
        if row.read_at is None:
            row.read_at = datetime.now(UTC)
        return to_notification(row)

    def mark_all_read(self, recipient_id):
        result = self.session.execute(
            update(db.Notification)
            .where(
                db.Notification.recipient_id == recipient_id,
                db.Notification.read_at.is_(None),
            )
            .values(read_at=func.now())
        )
        return result.rowcount

    # ---- helpers ----

    def _employees(self):
        return select(db.Employee).options(selectinload(db.Employee.department))

    def _claims(self):
        lines = selectinload(db.Claim.lines)
        return select(db.Claim).options(lines.selectinload(db.ExpenseLine.receipt))
