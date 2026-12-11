import asyncio
from collections.abc import Callable
from datetime import date

from pydantic import ValidationError

from claimdesk.domain.audit import audit
from claimdesk.domain.exceptions import (
    DuplicateReceiptError,
    InvalidClaimError,
    InvalidTransitionError,
    NotAllowedError,
    NotFoundError,
    PolicyViolationError,
    StaleClaimError,
)
from claimdesk.domain.models import (
    Category,
    Claim,
    ClaimStatus,
    Employee,
    Event,
    ExpenseLine,
    HistoryStep,
    Notification,
    Role,
)
from claimdesk.domain.notifications import Notifier, build_notifications, send_all
from claimdesk.domain.policies import ExpensePolicy
from claimdesk.domain.receipts import make_receipt
from claimdesk.domain.repository import ClaimRepository
from claimdesk.domain.workflow import check_editable, move, show


class ClaimService:
    def __init__(
        self,
        repository: ClaimRepository,
        policies: dict[Category, ExpensePolicy],
        notify: Callable[[list[Notification]], None],
        files,
        today: Callable[[], date] = date.today,
    ):
        self.repository = repository
        self.policies = policies
        self.notify = notify
        self.files = files
        self.today = today

    # ---- employee ----

    @audit
    def create(self, employee_id: int, title: str, lines: list[dict]) -> Claim:
        self._employee(employee_id)
        # a new claim has only new lines
        lines = [{**data, "id": 0} for data in lines]
        claim = self._build(employee_id, title, lines)
        self._check_lines(claim)
        claim = self.repository.add_claim(claim)
        self.repository.add_history(claim.id, HistoryStep(action="CREATED", actor_id=employee_id))
        return claim

    @audit
    def edit(
        self, claim_id: int, employee_id: int, title: str, lines: list[dict], version=None
    ) -> Claim:
        claim = self._own_claim(claim_id, employee_id)
        check_editable(claim)
        self._check_version(claim, version)

        # lines that are kept (they have an id) keep their receipt
        old_lines = {line.id: line for line in claim.lines}
        new_lines = []
        for data in lines:
            line_id = data.get("id") or 0
            receipt = None
            if line_id:
                if line_id not in old_lines:
                    raise InvalidClaimError("expense line not found")
                receipt = old_lines[line_id].receipt
            new_lines.append({**data, "id": line_id, "receipt": receipt})

        changed = self._build(employee_id, title, new_lines)
        claim.title = changed.title
        claim.lines = changed.lines
        self._check_lines(claim)
        return self.repository.save_claim(claim)

    @audit
    def add_receipt(
        self, claim_id: int, line_id: int, employee_id: int, file_name: str, data: bytes
    ) -> Claim:
        claim = self._own_claim(claim_id, employee_id)
        check_editable(claim)
        line = self._line(claim, line_id)
        receipt = make_receipt(file_name, data)
        if self.repository.receipt_exists(employee_id, receipt.sha256):
            raise DuplicateReceiptError("this receipt was already uploaded")
        receipt.stored_name = self.files.save(data)
        self.repository.add_receipt(line.id, employee_id, receipt)
        line.receipt = receipt
        return claim

    @audit
    def submit(self, claim_id: int, employee_id: int) -> Claim:
        claim = self._own_claim(claim_id, employee_id)
        employee = self._employee(employee_id)
        if employee.manager_id is None:
            raise InvalidClaimError("you have no manager to approve your claim")
        check_editable(claim)
        if not claim.lines:
            raise InvalidClaimError("add at least one expense line")
        self._check_lines(claim)
        for line in claim.lines:
            policy = self.policies[line.category]
            if line.receipt is None and policy.needs_receipt(line):
                raise PolicyViolationError(f'a receipt is needed for "{line.description}"')
        return self._change(claim, ClaimStatus.SUBMITTED, Event.SUBMITTED, employee, employee_id)

    # ---- manager and finance ----

    @audit
    def approve(self, claim_id: int, user_id: int, version=None) -> Claim:
        claim = self._claim(claim_id)
        user = self._employee(user_id)
        employee = self._employee(claim.employee_id)
        self._check_reviewer(claim, user, employee)
        self._check_version(claim, version)

        if claim.status == ClaimStatus.SUBMITTED and claim.needs_finance():
            return self._change(
                claim, ClaimStatus.MANAGER_APPROVED, Event.MANAGER_APPROVED, employee, user.id
            )

        # last approval, so take the money from this month's department budget
        today = self.today()
        budget = self.repository.get_budget(
            employee.department, today.year, today.month, for_update=True
        )
        budget.use(claim.total)
        self.repository.save_budget(budget, claim)
        return self._change(claim, ClaimStatus.APPROVED, Event.APPROVED, employee, user.id)

    @audit
    def return_claim(self, claim_id: int, user_id: int, note: str, version=None) -> Claim:
        return self._send_back(
            claim_id, user_id, note, version, ClaimStatus.RETURNED, Event.RETURNED
        )

    @audit
    def reject(self, claim_id: int, user_id: int, note: str, version=None) -> Claim:
        return self._send_back(
            claim_id, user_id, note, version, ClaimStatus.REJECTED, Event.REJECTED
        )

    @audit
    def pay(self, claim_id: int, user_id: int, idempotency_key: str | None = None) -> Claim:
        claim = self._claim(claim_id)
        user = self._employee(user_id)
        self._check_finance(user, claim)
        if claim.status != ClaimStatus.APPROVED:
            raise InvalidTransitionError(f"a {show(claim.status)} claim cannot be paid")
        employee = self._employee(claim.employee_id)
        self.repository.add_payment(claim, user.id, idempotency_key)
        return self._change(claim, ClaimStatus.PAID, Event.PAID, employee, user.id)

    # ---- helpers ----

    def _build(self, employee_id, title, lines):
        try:
            expense_lines = [ExpenseLine(**data) for data in lines]
            return Claim(employee_id=employee_id, title=title, lines=expense_lines)
        except ValidationError as exc:
            error = exc.errors()[0]
            field = str(error["loc"][-1]) if error["loc"] else "claim"
            message = error["msg"].removeprefix("Value error, ")
            raise InvalidClaimError(f"{field}: {message}") from exc

    def _check_lines(self, claim):
        for line in claim.lines:
            self.policies[line.category].check(line, self.today())

    def _employee(self, employee_id) -> Employee:
        employee = self.repository.get_employee(employee_id)
        if employee is None:
            raise NotFoundError("employee not found")
        return employee

    def _claim(self, claim_id) -> Claim:
        claim = self.repository.get_claim(claim_id)
        if claim is None:
            raise NotFoundError("claim not found")
        return claim

    def _own_claim(self, claim_id, employee_id) -> Claim:
        claim = self._claim(claim_id)
        if claim.employee_id != employee_id:
            raise NotAllowedError("you can only change your own claim")
        return claim

    def _line(self, claim, line_id):
        for line in claim.lines:
            if line.id == line_id:
                return line
        raise NotFoundError("expense line not found")

    def _check_version(self, claim, version):
        if version is not None and version != claim.version:
            raise StaleClaimError()

    def _check_manager(self, user, employee):
        if user.role != Role.MANAGER or employee.manager_id != user.id:
            raise NotAllowedError("only the employee's manager can do this")

    def _check_finance(self, user, claim):
        if user.role != Role.FINANCE:
            raise NotAllowedError("only finance can do this")
        if claim.employee_id == user.id:
            raise NotAllowedError("you cannot do this on your own claim")

    def _check_reviewer(self, claim, user, employee):
        # the manager decides SUBMITTED claims, finance decides MANAGER_APPROVED ones
        if claim.status == ClaimStatus.SUBMITTED:
            self._check_manager(user, employee)
        elif claim.status == ClaimStatus.MANAGER_APPROVED:
            self._check_finance(user, claim)
        else:
            raise InvalidTransitionError(f"the claim is already {show(claim.status)}")

    def _send_back(self, claim_id, user_id, note, version, status, event):
        claim = self._claim(claim_id)
        user = self._employee(user_id)
        employee = self._employee(claim.employee_id)
        self._check_reviewer(claim, user, employee)
        self._check_version(claim, version)
        if not note or not note.strip():
            raise InvalidClaimError("a note is needed")
        return self._change(claim, status, event, employee, user.id, note.strip())

    def _change(self, claim, status, event, employee, actor_id, note=None):
        move(claim, status)
        claim.note = note
        claim = self.repository.save_claim(claim)
        # who did it and when, the claim page shows this as a timeline
        step = HistoryStep(action=event.value, actor_id=actor_id, note=note)
        self.repository.add_history(claim.id, step)
        finance_ids = self.repository.get_finance_ids()
        self.notify(build_notifications(event, claim, employee, finance_ids))
        return claim


def send_now(notifiers: list[Notifier]) -> Callable[[list[Notification]], None]:
    # sends right away. only the demo uses this, the API sends in the background

    def notify(notifications):
        asyncio.run(send_all(notifiers, notifications))

    return notify
