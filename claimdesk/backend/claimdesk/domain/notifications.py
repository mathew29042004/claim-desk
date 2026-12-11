import asyncio
import logging
from abc import ABC, abstractmethod

from claimdesk.domain.models import Claim, Employee, Event, Notification
from claimdesk.domain.policies import rupees

logger = logging.getLogger("claimdesk.notifications")

DONE = {
    Event.SUBMITTED: "submitted",
    Event.MANAGER_APPROVED: "approved by the manager and is waiting for finance",
    Event.APPROVED: "approved",
    Event.RETURNED: "returned",
    Event.REJECTED: "rejected",
    Event.PAID: "paid",
}

TELL_FINANCE = {Event.MANAGER_APPROVED, Event.APPROVED}


class Notifier(ABC):
    @abstractmethod
    async def send(self, notification: Notification) -> None: ...


class EmailNotifier(Notifier):
    # just a stub for now, no real mail server connected

    async def send(self, notification: Notification) -> None:
        await asyncio.sleep(0.01)
        logger.info("email to employee %s: %s", notification.recipient_id, notification.event.value)


class InAppNotifier(Notifier):
    def __init__(self, repository):
        self.repository = repository

    async def send(self, notification: Notification) -> None:
        self.repository.add_notification(notification)


async def send_all(notifiers: list[Notifier], notifications: list[Notification]) -> None:
    jobs = []
    for notification in notifications:
        for notifier in notifiers:
            jobs.append(notifier.send(notification))
    results = await asyncio.gather(*jobs, return_exceptions=True)
    # don't let one failed email stop the rest
    for result in results:
        if isinstance(result, Exception):
            logger.error("notification failed: %s", result)


def build_notifications(
    event: Event, claim: Claim, employee: Employee, finance_ids: list[int]
) -> list[Notification]:
    message = f'{employee.name}\'s claim "{claim.title}" ({rupees(claim.total)}) was {DONE[event]}'

    recipients = [employee.id]
    if event == Event.SUBMITTED and employee.manager_id is not None:
        recipients.append(employee.manager_id)
    if event in TELL_FINANCE:
        for person in finance_ids:
            if person not in recipients:
                recipients.append(person)

    notifications = []
    for person in recipients:
        notifications.append(
            Notification(recipient_id=person, event=event, message=message, claim_id=claim.id)
        )
    return notifications
