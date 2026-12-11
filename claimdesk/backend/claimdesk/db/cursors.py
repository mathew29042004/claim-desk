# cursor = position of the last row of a page, saved as a string

from datetime import datetime

from claimdesk.domain.exceptions import BadRequestError
from claimdesk.domain.models import Claim, Notification


def claim_cursor(claim: Claim) -> str:
    return f"{claim.created_at.isoformat()}_{claim.id}"


def read_claim_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        when, claim_id = cursor.rsplit("_", 1)
        return datetime.fromisoformat(when), int(claim_id)
    except ValueError as exc:
        raise BadRequestError("the cursor is not valid") from exc


def notification_cursor(notification: Notification) -> str:
    return f"{int(notification.read)}_{notification.id}"


def read_notification_cursor(cursor: str) -> tuple[bool, int]:
    try:
        read, notification_id = cursor.split("_")
        return bool(int(read)), int(notification_id)
    except ValueError as exc:
        raise BadRequestError("the cursor is not valid") from exc
