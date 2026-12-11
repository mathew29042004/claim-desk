from abc import ABC, abstractmethod
from decimal import Decimal

from claimdesk.domain.exceptions import StaleClaimError
from claimdesk.domain.models import Claim, Employee, HistoryStep, Notification, Receipt, Role
from claimdesk.domain.policies import Budget


class ClaimRepository(ABC):
    # the storage methods ClaimService needs

    @abstractmethod
    def get_employee(self, employee_id: int) -> Employee | None: ...

    @abstractmethod
    def get_finance_ids(self) -> list[int]: ...

    @abstractmethod
    def add_claim(self, claim: Claim) -> Claim: ...

    @abstractmethod
    def get_claim(self, claim_id: int) -> Claim | None: ...

    @abstractmethod
    def save_claim(self, claim: Claim) -> Claim: ...

    @abstractmethod
    def receipt_exists(self, employee_id: int, sha256: str) -> bool: ...

    @abstractmethod
    def add_receipt(self, line_id: int, employee_id: int, receipt: Receipt) -> None: ...

    @abstractmethod
    def get_budget(
        self, department: str, year: int, month: int, for_update: bool = False
    ) -> Budget: ...

    @abstractmethod
    def save_budget(self, budget: Budget, claim: Claim) -> None: ...

    @abstractmethod
    def add_payment(self, claim: Claim, finance_id: int, idempotency_key: str | None) -> None: ...

    @abstractmethod
    def add_history(self, claim_id: int, step: HistoryStep) -> None: ...

    @abstractmethod
    def get_history(self, claim_id: int) -> list[HistoryStep]: ...


class InMemoryRepository(ClaimRepository):
    # simple in-memory version, for the demo and the domain tests

    def __init__(self, employees: list[Employee], budgets: dict[str, Decimal]):
        self.employees = {employee.id: employee for employee in employees}
        self.monthly_budgets = budgets
        self.claims: dict[int, Claim] = {}
        self.budgets: dict[tuple, Budget] = {}
        self.payments: list[dict] = []
        self.notifications: list[Notification] = []
        self.history: dict[int, list[HistoryStep]] = {}
        self.last_line_id = 0

    def get_employee(self, employee_id):
        return self.employees.get(employee_id)

    def get_finance_ids(self):
        return [e.id for e in self.employees.values() if e.role == Role.FINANCE]

    def add_claim(self, claim):
        claim.id = len(self.claims) + 1
        self._number_lines(claim)
        self.claims[claim.id] = claim.model_copy(deep=True)
        return claim

    def get_claim(self, claim_id):
        claim = self.claims.get(claim_id)
        return claim.model_copy(deep=True) if claim else None

    def save_claim(self, claim):
        if self.claims[claim.id].version != claim.version:
            raise StaleClaimError()
        claim.version += 1
        self._number_lines(claim)
        self.claims[claim.id] = claim.model_copy(deep=True)
        return claim

    def receipt_exists(self, employee_id, sha256):
        for claim in self.claims.values():
            if claim.employee_id != employee_id:
                continue
            for line in claim.lines:
                if line.receipt and line.receipt.sha256 == sha256:
                    return True
        return False

    def add_receipt(self, line_id, employee_id, receipt):
        for claim in self.claims.values():
            for line in claim.lines:
                if line.id == line_id:
                    line.receipt = receipt.model_copy()

    def get_budget(self, department, year, month, for_update=False):
        key = (department, year, month)
        if key not in self.budgets:
            amount = self.monthly_budgets[department]
            self.budgets[key] = Budget(department, year, month, amount)
        return self.budgets[key]

    def save_budget(self, budget, claim):
        self.budgets[(budget.department, budget.year, budget.month)] = budget

    def add_payment(self, claim, finance_id, idempotency_key):
        self.payments.append({"claim_id": claim.id, "amount": claim.total, "paid_by": finance_id})

    def add_history(self, claim_id, step):
        self.history.setdefault(claim_id, []).append(step.model_copy())

    def get_history(self, claim_id):
        return [step.model_copy() for step in self.history.get(claim_id, [])]

    def add_notification(self, notification):
        notification = notification.model_copy()
        notification.id = len(self.notifications) + 1
        self.notifications.append(notification)
        return notification

    def _number_lines(self, claim):
        # new lines have id 0, give them the next free id
        for line in claim.lines:
            if line.id == 0:
                self.last_line_id += 1
                line.id = self.last_line_id


class MemoryFiles:
    # keeps uploaded files in a dict, the API saves them to disk instead

    def __init__(self):
        self.files: dict[str, bytes] = {}

    def save(self, data: bytes) -> str:
        name = f"receipt-{len(self.files) + 1}"
        self.files[name] = data
        return name

    def read(self, name: str) -> bytes:
        return self.files[name]
