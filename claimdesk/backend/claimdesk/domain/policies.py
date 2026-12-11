from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from claimdesk.domain.exceptions import BudgetExceededError, PolicyViolationError
from claimdesk.domain.models import Category, ExpenseLine

MAX_AGE_DAYS = 60


def rupees(amount: Decimal) -> str:
    # indian grouping like the website: 1250000.5 -> ₹12,50,000.50
    whole, paise = f"{amount:.2f}".split(".")
    if len(whole) > 3:
        rest, last_three = whole[:-3], whole[-3:]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        groups.insert(0, rest)
        whole = ",".join(groups) + "," + last_three
    return f"₹{whole}.{paise}"


@dataclass
class Budget:
    department: str
    year: int
    month: int
    amount: Decimal
    used: Decimal = Decimal("0.00")

    @property
    def remaining(self) -> Decimal:
        return self.amount - self.used

    def check(self, total: Decimal) -> None:
        if total > self.remaining:
            raise BudgetExceededError(
                f"only {rupees(self.remaining)} is left in the {self.department} budget this month"
            )

    def use(self, total: Decimal) -> None:
        self.check(total)
        self.used += total


class ExpensePolicy:
    category: Category
    max_amount: Decimal
    # a receipt is needed when the amount is more than this
    receipt_over = Decimal(0)

    def check(self, line: ExpenseLine, today: date) -> None:
        if line.spent_on > today:
            raise PolicyViolationError("the expense date is in the future")
        if line.spent_on < today - timedelta(days=MAX_AGE_DAYS):
            raise PolicyViolationError(f"expenses older than {MAX_AGE_DAYS} days can't be claimed")
        if line.amount > self.max_amount:
            name = self.category.value.lower()
            raise PolicyViolationError(f"{name} is limited to {rupees(self.max_amount)} a line")

    def needs_receipt(self, line: ExpenseLine) -> bool:
        return line.amount > self.receipt_over


class TravelPolicy(ExpensePolicy):
    category = Category.TRAVEL
    max_amount = Decimal(30000)


class HotelPolicy(ExpensePolicy):
    category = Category.HOTEL
    max_amount = Decimal(8000)


class MealsPolicy(ExpensePolicy):
    category = Category.MEALS
    max_amount = Decimal(1500)
    receipt_over = Decimal(500)


class OfficePolicy(ExpensePolicy):
    category = Category.OFFICE
    max_amount = Decimal(5000)


def all_policies() -> dict[Category, ExpensePolicy]:
    policies = [TravelPolicy(), HotelPolicy(), MealsPolicy(), OfficePolicy()]
    return {policy.category: policy for policy in policies}
