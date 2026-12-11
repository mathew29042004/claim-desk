from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, field_validator

# claims above this need finance approval too
FINANCE_LIMIT = Decimal("25000")
MAX_LINES = 20

# 2 decimals and at most 12 digits, same as numeric(12,2) in the database
Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class Role(str, Enum):
    EMPLOYEE = "EMPLOYEE"
    MANAGER = "MANAGER"
    FINANCE = "FINANCE"


class Category(str, Enum):
    TRAVEL = "TRAVEL"
    HOTEL = "HOTEL"
    MEALS = "MEALS"
    OFFICE = "OFFICE"


class ClaimStatus(str, Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    MANAGER_APPROVED = "MANAGER_APPROVED"
    APPROVED = "APPROVED"
    RETURNED = "RETURNED"
    REJECTED = "REJECTED"
    PAID = "PAID"


class Event(str, Enum):
    SUBMITTED = "SUBMITTED"
    MANAGER_APPROVED = "MANAGER_APPROVED"
    APPROVED = "APPROVED"
    RETURNED = "RETURNED"
    REJECTED = "REJECTED"
    PAID = "PAID"


def now() -> datetime:
    return datetime.now(UTC)


class Employee(BaseModel):
    id: int
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    department: str
    role: Role = Role.EMPLOYEE
    manager_id: int | None = None


class Receipt(BaseModel):
    file_name: str
    content_type: str
    size: int
    sha256: str
    stored_name: str = ""


class ExpenseLine(BaseModel):
    id: int = 0
    category: Category
    spent_on: date
    description: str = Field(min_length=3, max_length=200)
    amount: Money
    receipt: Receipt | None = None

    @field_validator("description", mode="before")
    @classmethod
    def strip_description(cls, value):
        return value.strip() if isinstance(value, str) else value


class Claim(BaseModel):
    id: int = 0
    employee_id: int
    title: str = Field(min_length=3, max_length=100)
    lines: list[ExpenseLine] = Field(default_factory=list, max_length=MAX_LINES)
    status: ClaimStatus = ClaimStatus.DRAFT
    note: str | None = None
    version: int = 1
    created_at: datetime = Field(default_factory=now)

    @field_validator("title", mode="before")
    @classmethod
    def strip_title(cls, value):
        return value.strip() if isinstance(value, str) else value

    @property
    def total(self) -> Decimal:
        total = Decimal("0.00")
        for line in self.lines:
            total += line.amount
        return total

    def needs_finance(self) -> bool:
        return self.total > FINANCE_LIMIT


class Notification(BaseModel):
    id: int = 0
    recipient_id: int
    event: Event
    message: str
    claim_id: int
    read: bool = False
    created_at: datetime = Field(default_factory=now)


class HistoryStep(BaseModel):
    # one step in the life of a claim: CREATED, then the same names as Event

    action: str
    actor_id: int
    note: str | None = None
    at: datetime = Field(default_factory=now)


class User(BaseModel):
    # login details of an employee

    employee_id: int
    email: str
    password_hash: str
    failed_logins: int = 0
    locked_until: datetime | None = None
