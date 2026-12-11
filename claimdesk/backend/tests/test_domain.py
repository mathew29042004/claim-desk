import asyncio
from datetime import date, timedelta
from decimal import Decimal

import pytest

from claimdesk.domain.exceptions import (
    BudgetExceededError,
    DuplicateReceiptError,
    InvalidClaimError,
    InvalidReceiptError,
    InvalidTransitionError,
    NotAllowedError,
    NotFoundError,
    PolicyViolationError,
    StaleClaimError,
)
from claimdesk.domain.models import ClaimStatus, Event
from claimdesk.domain.notifications import send_all
from claimdesk.domain.policies import all_policies, rupees
from claimdesk.domain.receipts import clean_name, make_receipt
from claimdesk.domain.repository import InMemoryRepository, MemoryFiles
from claimdesk.domain.service import ClaimService
from claimdesk.domain.workflow import can_move
from claimdesk.people import DEPARTMENTS, demo_employees

SURESH, ARJUN, MEENA, LAKSHMI, FARHAN, DIVYA, KARTHIK, PRIYA = range(1, 9)
TODAY = date(2026, 6, 15)
DAY = date(2026, 6, 10)


def line(category="OFFICE", amount="1000", description="Keyboard", spent_on=DAY, **extra):
    return {
        "category": category,
        "amount": amount,
        "description": description,
        "spent_on": spent_on,
        **extra,
    }


def pdf(text="bill"):
    return b"%PDF-1.7 " + text.encode()


@pytest.fixture
def sent():
    return []


@pytest.fixture
def repo():
    return InMemoryRepository(demo_employees(), DEPARTMENTS)


@pytest.fixture
def service(repo, sent):
    return ClaimService(repo, all_policies(), sent.extend, MemoryFiles(), lambda: TODAY)


@pytest.fixture
def make_claim(service):
    # a claim of Divya with receipts on every line
    def do_make(*amounts, category="OFFICE", employee=DIVYA, submit=True):
        lines = [line(category, amount) for amount in amounts or ["1000"]]
        claim = service.create(employee, "Office things", lines)
        for item in claim.lines:
            text = f"{claim.id}-{item.id}"
            claim = service.add_receipt(claim.id, item.id, employee, "bill.pdf", pdf(text))
        if submit:
            claim = service.submit(claim.id, employee)
        return claim

    return do_make


# ---- models and lines ----


def test_create_saves_a_draft_with_the_total(service):
    claim = service.create(DIVYA, "Trip", [line(amount="1200.50"), line(amount="99.50")])
    assert claim.status == ClaimStatus.DRAFT
    assert claim.total == Decimal("1300.00")
    assert [item.id for item in claim.lines] == [1, 2]


@pytest.mark.parametrize("amount", ["0", "-5", "10.555"])
def test_bad_amounts_are_refused(service, amount):
    with pytest.raises(InvalidClaimError):
        service.create(DIVYA, "Trip", [line(amount=amount)])


def test_money_is_decimal_not_float(service):
    claim = service.create(DIVYA, "Trip", [line(amount="0.10"), line(amount="0.20")])
    assert claim.total == Decimal("0.30")


@pytest.mark.parametrize("title", ["ab", "x" * 101, "   "])
def test_bad_titles_are_refused(service, title):
    with pytest.raises(InvalidClaimError):
        service.create(DIVYA, title, [line()])


def test_short_description_is_refused(service):
    with pytest.raises(InvalidClaimError):
        service.create(DIVYA, "Trip", [line(description="ab")])


def test_more_than_20_lines_is_refused(service):
    with pytest.raises(InvalidClaimError):
        service.create(DIVYA, "Trip", [line(amount="10")] * 21)


# ---- policies ----


def test_rupees_use_indian_grouping():
    assert rupees(Decimal("450.5")) == "₹450.50"
    assert rupees(Decimal("30000")) == "₹30,000.00"
    assert rupees(Decimal("200000")) == "₹2,00,000.00"
    assert rupees(Decimal("12500000.75")) == "₹1,25,00,000.75"


@pytest.mark.parametrize(
    "category, limit", [("TRAVEL", 30000), ("HOTEL", 8000), ("MEALS", 1500), ("OFFICE", 5000)]
)
def test_each_category_has_a_limit(service, category, limit):
    service.create(DIVYA, "Trip", [line(category, str(limit))])
    with pytest.raises(PolicyViolationError):
        service.create(DIVYA, "Trip", [line(category, str(limit + 1))])


def test_future_and_old_dates_are_refused(service):
    with pytest.raises(PolicyViolationError):
        service.create(DIVYA, "Trip", [line(spent_on=TODAY + timedelta(days=1))])
    with pytest.raises(PolicyViolationError):
        service.create(DIVYA, "Trip", [line(spent_on=TODAY - timedelta(days=61))])
    service.create(DIVYA, "Trip", [line(spent_on=TODAY - timedelta(days=60))])


def test_small_meals_need_no_receipt(service):
    claim = service.create(DIVYA, "Lunch", [line("MEALS", "500")])
    assert service.submit(claim.id, DIVYA).status == ClaimStatus.SUBMITTED


def test_missing_receipt_blocks_submit(service):
    claim = service.create(DIVYA, "Lunch", [line("MEALS", "501")])
    with pytest.raises(PolicyViolationError, match="receipt"):
        service.submit(claim.id, DIVYA)


# ---- receipts ----


def test_receipt_types_are_read_from_the_bytes():
    assert make_receipt("a.pdf", pdf()).content_type == "application/pdf"
    assert make_receipt("a.png", b"\x89PNG\r\n\x1a\nxx").content_type == "image/png"
    assert make_receipt("a.jpg", b"\xff\xd8\xffxx").content_type == "image/jpeg"
    with pytest.raises(InvalidReceiptError):
        make_receipt("looks-fine.pdf", b"MZ not really a pdf")


def test_empty_and_big_files_are_refused():
    with pytest.raises(InvalidReceiptError):
        make_receipt("a.pdf", b"")
    with pytest.raises(InvalidReceiptError):
        make_receipt("a.pdf", b"%PDF-" + b"x" * (5 * 1024 * 1024))


def test_file_names_lose_their_folders():
    assert clean_name("../../etc/passwd.pdf") == "passwd.pdf"
    assert clean_name("C:\\bills\\taxi.png") == "taxi.png"
    assert clean_name("") == "receipt"


def test_same_receipt_twice_is_a_duplicate(service):
    first = service.create(DIVYA, "Trip", [line()])
    second = service.create(DIVYA, "Trip 2", [line()])
    service.add_receipt(first.id, first.lines[0].id, DIVYA, "a.pdf", pdf("same"))
    with pytest.raises(DuplicateReceiptError):
        service.add_receipt(second.id, second.lines[0].id, DIVYA, "b.pdf", pdf("same"))


def test_someone_else_may_upload_the_same_file(service):
    mine = service.create(DIVYA, "Trip", [line()])
    theirs = service.create(KARTHIK, "Trip", [line()])
    service.add_receipt(mine.id, mine.lines[0].id, DIVYA, "a.pdf", pdf("taxi"))
    service.add_receipt(theirs.id, theirs.lines[0].id, KARTHIK, "a.pdf", pdf("taxi"))


def test_receipt_on_a_missing_line(service):
    claim = service.create(DIVYA, "Trip", [line()])
    with pytest.raises(NotFoundError):
        service.add_receipt(claim.id, 99, DIVYA, "a.pdf", pdf())


# ---- edit ----


def test_edit_keeps_receipts_of_kept_lines(service):
    claim = service.create(DIVYA, "Trip", [line(), line(description="Mouse")])
    keep, drop = claim.lines
    service.add_receipt(claim.id, keep.id, DIVYA, "a.pdf", pdf())
    lines = [line(id=keep.id, amount="1500"), line(description="Cable")]
    claim = service.edit(claim.id, DIVYA, "Trip again", lines)
    assert claim.title == "Trip again"
    assert claim.total == Decimal("2500")
    assert claim.lines[0].receipt is not None
    assert claim.lines[1].receipt is None
    assert drop.id not in [item.id for item in claim.lines]


def test_only_drafts_and_returned_claims_can_be_edited(service, make_claim):
    claim = make_claim()
    with pytest.raises(InvalidTransitionError):
        service.edit(claim.id, DIVYA, "Changed", [line()])


def test_cannot_edit_someone_elses_claim(service):
    claim = service.create(DIVYA, "Trip", [line()])
    with pytest.raises(NotAllowedError):
        service.edit(claim.id, KARTHIK, "Mine now", [line()])


def test_edit_with_an_old_version_is_stale(service):
    claim = service.create(DIVYA, "Trip", [line()])
    service.edit(claim.id, DIVYA, "Trip 2", [line()])
    with pytest.raises(StaleClaimError):
        service.edit(claim.id, DIVYA, "Trip 3", [line()], version=claim.version)


# ---- submit and decide ----


def test_submit_needs_lines(service):
    claim = service.create(DIVYA, "Nothing yet", [])
    with pytest.raises(InvalidClaimError):
        service.submit(claim.id, DIVYA)


def test_person_without_a_manager_cannot_submit(service):
    claim = service.create(SURESH, "Trip", [line("MEALS", "100")])
    with pytest.raises(InvalidClaimError, match="manager"):
        service.submit(claim.id, SURESH)


def test_small_claim_only_needs_the_manager(service, make_claim):
    claim = make_claim("5000", "5000", "5000", "5000", "5000")
    assert claim.total == Decimal("25000")
    assert service.approve(claim.id, ARJUN).status == ClaimStatus.APPROVED


def test_big_claim_also_needs_finance(service, make_claim):
    claim = make_claim("25000.01", category="TRAVEL")
    claim = service.approve(claim.id, ARJUN)
    assert claim.status == ClaimStatus.MANAGER_APPROVED
    claim = service.approve(claim.id, LAKSHMI)
    assert claim.status == ClaimStatus.APPROVED


def test_only_the_manager_can_decide_first(service, make_claim):
    claim = make_claim()
    for person in (DIVYA, KARTHIK, MEENA, LAKSHMI):
        with pytest.raises(NotAllowedError):
            service.approve(claim.id, person)


def test_manager_cannot_do_the_finance_step(service, make_claim):
    claim = make_claim("26000", category="TRAVEL")
    service.approve(claim.id, ARJUN)
    with pytest.raises(NotAllowedError):
        service.approve(claim.id, ARJUN)


def test_finance_cannot_approve_or_pay_their_own_claim(service, make_claim):
    claim = make_claim("26000", category="TRAVEL", employee=LAKSHMI)
    service.approve(claim.id, SURESH)
    with pytest.raises(NotAllowedError):
        service.approve(claim.id, LAKSHMI)
    service.approve(claim.id, FARHAN)
    with pytest.raises(NotAllowedError):
        service.pay(claim.id, LAKSHMI)
    assert service.pay(claim.id, FARHAN).status == ClaimStatus.PAID


def test_return_then_fix_and_submit_again(service, make_claim):
    claim = make_claim()
    claim = service.return_claim(claim.id, ARJUN, "Add the shop name")
    assert claim.status == ClaimStatus.RETURNED
    assert claim.note == "Add the shop name"
    lines = [line(id=claim.lines[0].id, description="Keyboard from Croma")]
    service.edit(claim.id, DIVYA, "Office things", lines)
    claim = service.submit(claim.id, DIVYA)
    assert claim.status == ClaimStatus.SUBMITTED
    assert claim.note is None


def test_finance_can_return_or_reject(service, make_claim):
    first = make_claim("26000", category="TRAVEL")
    service.approve(first.id, ARJUN)
    assert service.return_claim(first.id, FARHAN, "Wrong date").status == ClaimStatus.RETURNED
    second = make_claim("27000", category="TRAVEL")
    service.approve(second.id, ARJUN)
    assert service.reject(second.id, FARHAN, "Not a work trip").status == ClaimStatus.REJECTED


def test_return_and_reject_need_a_note(service, make_claim):
    claim = make_claim()
    with pytest.raises(InvalidClaimError):
        service.reject(claim.id, ARJUN, "   ")
    with pytest.raises(InvalidClaimError):
        service.return_claim(claim.id, ARJUN, "")


def test_rejected_and_paid_are_final(service, make_claim):
    claim = make_claim()
    service.reject(claim.id, ARJUN, "No")
    with pytest.raises(InvalidTransitionError):
        service.approve(claim.id, ARJUN)
    with pytest.raises(InvalidTransitionError):
        service.submit(claim.id, DIVYA)


def test_deciding_with_an_old_version_is_stale(service, make_claim):
    claim = make_claim()
    with pytest.raises(StaleClaimError):
        service.approve(claim.id, ARJUN, version=claim.version - 1)


def test_workflow_table():
    S = ClaimStatus
    assert can_move(S.DRAFT, S.SUBMITTED)
    assert can_move(S.SUBMITTED, S.MANAGER_APPROVED)
    assert not can_move(S.DRAFT, S.APPROVED)
    assert not can_move(S.MANAGER_APPROVED, S.MANAGER_APPROVED)
    assert not can_move(S.PAID, S.APPROVED)
    assert not can_move(S.REJECTED, S.SUBMITTED)


# ---- budget and pay ----


def test_approval_uses_the_budget(service, repo, make_claim):
    claim = make_claim("4000")
    service.approve(claim.id, ARJUN)
    budget = repo.get_budget("Engineering", 2026, 6)
    assert budget.used == Decimal("4000")
    assert budget.remaining == Decimal("196000")


def test_approval_over_the_budget_is_refused(service, repo, make_claim):
    repo.get_budget("Engineering", 2026, 6).used = Decimal("196000.50")
    claim = make_claim("4000")
    with pytest.raises(BudgetExceededError):
        service.approve(claim.id, ARJUN)
    assert repo.get_claim(claim.id).status == ClaimStatus.SUBMITTED


def test_manager_step_of_a_big_claim_does_not_use_the_budget(service, repo, make_claim):
    claim = make_claim("26000", category="TRAVEL")
    service.approve(claim.id, ARJUN)
    assert repo.get_budget("Engineering", 2026, 6).used == 0


def test_history_keeps_every_step_with_who_did_it(service, repo, make_claim):
    claim = make_claim("26000", category="TRAVEL")
    service.approve(claim.id, ARJUN)
    service.return_claim(claim.id, LAKSHMI, "Add the boarding pass")
    steps = repo.get_history(claim.id)
    assert [step.action for step in steps] == [
        "CREATED",
        "SUBMITTED",
        "MANAGER_APPROVED",
        "RETURNED",
    ]
    assert [step.actor_id for step in steps] == [DIVYA, DIVYA, ARJUN, LAKSHMI]
    assert steps[-1].note == "Add the boarding pass"


def test_failed_step_adds_no_history(service, repo, make_claim):
    claim = make_claim()
    with pytest.raises(NotAllowedError):
        service.approve(claim.id, MEENA)
    assert len(repo.get_history(claim.id)) == 2


def test_pay_only_approved_claims(service, repo, make_claim):
    claim = make_claim()
    with pytest.raises(InvalidTransitionError):
        service.pay(claim.id, LAKSHMI)
    service.approve(claim.id, ARJUN)
    with pytest.raises(NotAllowedError):
        service.pay(claim.id, ARJUN)
    assert service.pay(claim.id, LAKSHMI).status == ClaimStatus.PAID
    with pytest.raises(InvalidTransitionError):
        service.pay(claim.id, LAKSHMI)
    assert len(repo.payments) == 1


# ---- notifications ----


def recipients(sent, event):
    return sorted(item.recipient_id for item in sent if item.event == event)


def test_who_is_notified(service, make_claim, sent):
    claim = make_claim("26000", category="TRAVEL")
    service.approve(claim.id, ARJUN)
    service.approve(claim.id, LAKSHMI)
    service.pay(claim.id, FARHAN)
    assert recipients(sent, Event.SUBMITTED) == [ARJUN, DIVYA]
    assert recipients(sent, Event.MANAGER_APPROVED) == [LAKSHMI, FARHAN, DIVYA]
    assert recipients(sent, Event.APPROVED) == [LAKSHMI, FARHAN, DIVYA]
    assert recipients(sent, Event.PAID) == [DIVYA]
    assert "₹26,000" in sent[0].message


def test_failed_action_sends_nothing(service, make_claim, sent):
    claim = make_claim()
    sent.clear()
    with pytest.raises(NotAllowedError):
        service.approve(claim.id, KARTHIK)
    assert sent == []


def test_one_failed_notifier_does_not_stop_the_others(service, make_claim, sent):
    class Broken:
        async def send(self, notification):
            raise RuntimeError("mail server down")

    class Keep:
        def __init__(self):
            self.got = []

        async def send(self, notification):
            self.got.append(notification)

    make_claim()
    keep = Keep()
    asyncio.run(send_all([Broken(), keep], sent))
    assert len(keep.got) == len(sent) == 2
