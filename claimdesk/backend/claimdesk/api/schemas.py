from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field

from claimdesk.domain.models import Category, Claim, ClaimStatus, Employee, Event, Role
from claimdesk.domain.policies import Budget

# the domain checks the real limits, these only stop silly big inputs


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    department: str
    role: Role

    @classmethod
    def build(cls, employee: Employee) -> "UserOut":
        return cls(
            id=employee.id,
            name=employee.name,
            email=employee.email,
            department=employee.department,
            role=employee.role,
        )


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class LineIn(BaseModel):
    id: int | None = None
    category: Category
    spent_on: date
    description: str = Field(max_length=500)
    amount: Decimal


class ClaimIn(BaseModel):
    title: str = Field(max_length=500)
    lines: list[LineIn] = Field(default_factory=list, max_length=50)


class ClaimEditIn(ClaimIn):
    version: int | None = None


class ApproveIn(BaseModel):
    version: int | None = None


class NoteIn(BaseModel):
    note: str = Field(min_length=1, max_length=500)
    version: int | None = None


class ReceiptOut(BaseModel):
    file_name: str
    content_type: str
    size: int


class LineOut(BaseModel):
    id: int
    category: Category
    spent_on: date
    description: str
    amount: Decimal
    receipt: ReceiptOut | None


class ClaimOut(BaseModel):
    id: int
    employee_id: int
    employee_name: str
    department: str
    title: str
    status: ClaimStatus
    total: Decimal
    needs_finance: bool
    note: str | None
    version: int
    created_at: datetime
    lines: list[LineOut]

    @classmethod
    def build(cls, claim: Claim, employee: Employee) -> "ClaimOut":
        lines = []
        for line in claim.lines:
            receipt = None
            if line.receipt:
                receipt = ReceiptOut(
                    file_name=line.receipt.file_name,
                    content_type=line.receipt.content_type,
                    size=line.receipt.size,
                )
            lines.append(LineOut(**line.model_dump(exclude={"receipt"}), receipt=receipt))
        return cls(
            id=claim.id,
            employee_id=claim.employee_id,
            employee_name=employee.name,
            department=employee.department,
            title=claim.title,
            status=claim.status,
            total=claim.total,
            needs_finance=claim.needs_finance(),
            note=claim.note,
            version=claim.version,
            created_at=claim.created_at,
            lines=lines,
        )


class HistoryOut(BaseModel):
    action: str
    actor_name: str
    note: str | None
    at: datetime


class ClaimPage(BaseModel):
    items: list[ClaimOut]
    next_cursor: str | None


class BudgetOut(BaseModel):
    department: str
    year: int
    month: int
    amount: Decimal
    used: Decimal
    remaining: Decimal

    @classmethod
    def build(cls, budget: Budget) -> "BudgetOut":
        return cls(
            department=budget.department,
            year=budget.year,
            month=budget.month,
            amount=budget.amount,
            used=budget.used,
            remaining=budget.remaining,
        )


class NotificationOut(BaseModel):
    id: int
    event: Event
    message: str
    claim_id: int
    read: bool
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    next_cursor: str | None


class CountOut(BaseModel):
    count: int
