from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

Money = Numeric(12, 2)
Timestamp = DateTime(timezone=True)


class Base(DeclarativeBase):
    pass


def primary_key():
    return mapped_column(BigInteger, Identity(), primary_key=True)


def foreign_key(target, index=True, nullable=False, ondelete=None):
    return mapped_column(
        BigInteger, ForeignKey(target, ondelete=ondelete), index=index, nullable=nullable
    )


def created():
    return mapped_column(Timestamp, server_default=func.now())


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (CheckConstraint("monthly_budget > 0", name="ck_departments_budget"),)
    id: Mapped[int] = primary_key()
    name: Mapped[str] = mapped_column(Text, unique=True)
    monthly_budget: Mapped[Decimal] = mapped_column(Money)


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint("role IN ('EMPLOYEE', 'MANAGER', 'FINANCE')", name="ck_employees_role"),
    )
    id: Mapped[int] = primary_key()
    department_id: Mapped[int] = foreign_key("departments.id")
    manager_id: Mapped[int | None] = foreign_key("employees.id", nullable=True)
    name: Mapped[str] = mapped_column(Text)
    email: Mapped[str] = mapped_column(Text, unique=True)
    role: Mapped[str] = mapped_column(Text)
    department: Mapped[Department] = relationship(lazy="raise")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = primary_key()
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), unique=True)
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    failed_logins: Mapped[int] = mapped_column(server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(Timestamp)


class Claim(Base):
    __tablename__ = "claims"
    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 3 AND 100", name="ck_claims_title"),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'MANAGER_APPROVED', 'APPROVED', 'RETURNED', "
            "'REJECTED', 'PAID')",
            name="ck_claims_status",
        ),
        CheckConstraint("total >= 0", name="ck_claims_total"),
        Index("ix_claims_employee", "employee_id", text("created_at DESC"), text("id DESC")),
        # search on the title, see docs/PERF.md
        Index(
            "ix_claims_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
        Index(
            "ix_claims_submitted",
            "employee_id",
            text("created_at DESC"),
            text("id DESC"),
            postgresql_where=text("status = 'SUBMITTED'"),
        ),
        Index(
            "ix_claims_finance",
            "status",
            text("created_at DESC"),
            text("id DESC"),
            postgresql_where=text("status IN ('MANAGER_APPROVED', 'APPROVED')"),
        ),
    )
    id: Mapped[int] = primary_key()
    employee_id: Mapped[int] = foreign_key("employees.id", index=False)
    title: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    total: Mapped[Decimal] = mapped_column(Money)
    note: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(server_default=text("1"))
    created_at: Mapped[datetime] = created()
    lines: Mapped[list["ExpenseLine"]] = relationship(lazy="raise", order_by="ExpenseLine.id")


class ExpenseLine(Base):
    __tablename__ = "expense_lines"
    __table_args__ = (
        CheckConstraint(
            "category IN ('TRAVEL', 'HOTEL', 'MEALS', 'OFFICE')", name="ck_expense_lines_category"
        ),
        CheckConstraint("length(description) BETWEEN 3 AND 200", name="ck_expense_lines_text"),
        CheckConstraint("amount > 0", name="ck_expense_lines_amount"),
    )
    id: Mapped[int] = primary_key()
    claim_id: Mapped[int] = foreign_key("claims.id", ondelete="CASCADE")
    category: Mapped[str] = mapped_column(Text)
    spent_on: Mapped[date]
    description: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Money)
    receipt: Mapped["Receipt | None"] = relationship(lazy="raise")


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = (
        # the same file can't be uploaded twice by one person
        UniqueConstraint("employee_id", "sha256", name="uq_receipts_file"),
        CheckConstraint("length(sha256) = 64", name="ck_receipts_sha256"),
        CheckConstraint(
            "content_type IN ('application/pdf', 'image/png', 'image/jpeg')",
            name="ck_receipts_type",
        ),
        CheckConstraint("size BETWEEN 1 AND 5242880", name="ck_receipts_size"),
    )
    id: Mapped[int] = primary_key()
    line_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("expense_lines.id", ondelete="CASCADE"), unique=True
    )
    employee_id: Mapped[int] = foreign_key("employees.id", index=False)
    sha256: Mapped[str] = mapped_column(Text)
    file_name: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    size: Mapped[int]
    stored_name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("department_id", "year", "month", name="uq_budgets_month"),
        CheckConstraint("month BETWEEN 1 AND 12", name="ck_budgets_month"),
        CheckConstraint("used >= 0 AND used <= amount", name="ck_budgets_used"),
    )
    id: Mapped[int] = primary_key()
    department_id: Mapped[int] = foreign_key("departments.id", index=False)
    year: Mapped[int]
    month: Mapped[int]
    amount: Mapped[Decimal] = mapped_column(Money)
    used: Mapped[Decimal] = mapped_column(Money)


class Payment(Base):
    # append only, a payment is never changed
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_amount"),
        Index(
            "uq_payments_key",
            "paid_by",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )
    id: Mapped[int] = primary_key()
    # unique, so a claim can only be paid once
    claim_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("claims.id"), unique=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    paid_by: Mapped[int] = foreign_key("employees.id")
    idempotency_key: Mapped[str | None] = mapped_column(Text)
    paid_at: Mapped[datetime] = created()


class ClaimHistory(Base):
    # append only, one row for each step of a claim
    __tablename__ = "claim_history"
    __table_args__ = (
        CheckConstraint(
            "action IN ('CREATED', 'SUBMITTED', 'MANAGER_APPROVED', 'APPROVED', "
            "'RETURNED', 'REJECTED', 'PAID')",
            name="ck_claim_history_action",
        ),
    )
    id: Mapped[int] = primary_key()
    claim_id: Mapped[int] = foreign_key("claims.id")
    actor_id: Mapped[int] = foreign_key("employees.id")
    action: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index(
            "ix_notifications_unread",
            "recipient_id",
            "id",
            postgresql_where=text("read_at IS NULL"),
        ),
    )
    id: Mapped[int] = primary_key()
    recipient_id: Mapped[int] = foreign_key("employees.id")
    event: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB)
    read_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = created()


class Outbox(Base):
    __tablename__ = "notification_outbox"
    __table_args__ = (
        CheckConstraint("status IN ('NEW', 'SENT', 'FAILED')", name="ck_outbox_status"),
        Index("ix_outbox_new", "id", postgresql_where=text("status = 'NEW'")),
    )
    id: Mapped[int] = primary_key()
    recipient_id: Mapped[int] = foreign_key("employees.id")
    event: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text, server_default="NEW")
    attempts: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = created()
    sent_at: Mapped[datetime | None] = mapped_column(Timestamp)
