# Day 1 demo, runs the claim rules without a database
# python -m claimdesk.demo

import logging
from datetime import date, timedelta

from claimdesk.domain.exceptions import ClaimDeskError
from claimdesk.domain.notifications import EmailNotifier, InAppNotifier
from claimdesk.domain.policies import all_policies, rupees
from claimdesk.domain.repository import InMemoryRepository, MemoryFiles
from claimdesk.domain.service import ClaimService, send_now
from claimdesk.people import DEPARTMENTS, demo_employees

DIVYA, KARTHIK, ARJUN, LAKSHMI = 6, 7, 2, 4

# fake files, only the first bytes matter for the type check
TICKET = b"%PDF-1.7 flight ticket chennai to delhi"
HOTEL_BILL = b"%PDF-1.7 hotel bill"
LUNCH_BILL = b"\xff\xd8\xff lunch bill photo"


def step(text):
    print(f"\n-- {text}")


def try_it(text, action):
    try:
        action()
        print(f"   {text}: worked (it should not have)")
    except ClaimDeskError as exc:
        print(f"   {text}: refused, {type(exc).__name__}: {exc}")


def main():
    logging.basicConfig(level=logging.WARNING)
    repo = InMemoryRepository(demo_employees(), DEPARTMENTS)
    notify = send_now([EmailNotifier(), InAppNotifier(repo)])
    service = ClaimService(repo, all_policies(), notify, MemoryFiles())
    last_week = date.today() - timedelta(days=7)

    step("Divya creates a claim for her Delhi trip")
    lines = [
        {
            "category": "TRAVEL",
            "spent_on": last_week,
            "description": "Flight",
            "amount": "21500.00",
        },
        {
            "category": "HOTEL",
            "spent_on": last_week,
            "description": "Hotel, 1 night",
            "amount": "6200",
        },
        {"category": "MEALS", "spent_on": last_week, "description": "Lunch", "amount": "450.50"},
    ]
    claim = service.create(DIVYA, "Client visit to Delhi", lines)
    print(f"   claim {claim.id}: {claim.status.value}, total {rupees(claim.total)}")

    step("Policy checks")
    too_much = [
        {"category": "MEALS", "spent_on": last_week, "description": "Dinner", "amount": 2000}
    ]
    try_it("meals of ₹2,000", lambda: service.create(DIVYA, "Dinner", too_much))
    future = [
        {
            "category": "OFFICE",
            "spent_on": date.today() + timedelta(days=3),
            "description": "Mouse",
            "amount": 800,
        }
    ]
    try_it("expense in the future", lambda: service.create(DIVYA, "Mouse", future))
    try_it("submit without receipts", lambda: service.submit(claim.id, DIVYA))

    step("Divya uploads the receipts")
    flight, hotel, lunch = claim.lines
    service.add_receipt(claim.id, flight.id, DIVYA, "ticket.pdf", TICKET)
    service.add_receipt(claim.id, hotel.id, DIVYA, "hotel.pdf", HOTEL_BILL)
    print("   2 receipts saved (lunch is under ₹500, so it needs none)")
    try_it(
        "same ticket again", lambda: service.add_receipt(claim.id, lunch.id, DIVYA, "t.pdf", TICKET)
    )
    try_it("a text file", lambda: service.add_receipt(claim.id, lunch.id, DIVYA, "a.pdf", b"hello"))

    step("Divya submits, the total is above ₹25,000")
    claim = service.submit(claim.id, DIVYA)
    print(f"   {claim.status.value}")
    try_it("Karthik approves it", lambda: service.approve(claim.id, KARTHIK))

    step("Arjun (her manager) approves")
    claim = service.approve(claim.id, ARJUN)
    print(f"   {claim.status.value}, finance has to approve too")

    step("Lakshmi (finance) approves and pays")
    claim = service.approve(claim.id, LAKSHMI)
    budget = repo.get_budget("Engineering", date.today().year, date.today().month)
    print(f"   {claim.status.value}, Engineering budget left: {rupees(budget.remaining)}")
    claim = service.pay(claim.id, LAKSHMI)
    print(f"   {claim.status.value}")
    try_it("pay it again", lambda: service.pay(claim.id, LAKSHMI))

    step("Notifications")
    for item in repo.notifications:
        name = repo.get_employee(item.recipient_id).name
        print(f"   to {name}: {item.message}")


if __name__ == "__main__":
    main()
