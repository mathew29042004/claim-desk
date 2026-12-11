from claimdesk.domain.exceptions import InvalidTransitionError
from claimdesk.domain.models import Claim, ClaimStatus

# where a claim can go from each status
NEXT = {
    ClaimStatus.DRAFT: {ClaimStatus.SUBMITTED},
    ClaimStatus.RETURNED: {ClaimStatus.SUBMITTED},
    ClaimStatus.SUBMITTED: {
        ClaimStatus.MANAGER_APPROVED,
        ClaimStatus.APPROVED,
        ClaimStatus.RETURNED,
        ClaimStatus.REJECTED,
    },
    ClaimStatus.MANAGER_APPROVED: {
        ClaimStatus.APPROVED,
        ClaimStatus.RETURNED,
        ClaimStatus.REJECTED,
    },
    ClaimStatus.APPROVED: {ClaimStatus.PAID},
}

# the employee can only change the claim in these
EDITABLE = {ClaimStatus.DRAFT, ClaimStatus.RETURNED}


def can_move(old: ClaimStatus, new: ClaimStatus) -> bool:
    return new in NEXT.get(old, set())


def move(claim: Claim, new: ClaimStatus) -> None:
    if not can_move(claim.status, new):
        raise InvalidTransitionError(f"a {show(claim.status)} claim cannot become {show(new)}")
    claim.status = new


def check_editable(claim: Claim) -> None:
    if claim.status not in EDITABLE:
        raise InvalidTransitionError(f"a {show(claim.status)} claim cannot be changed")


def show(status: ClaimStatus) -> str:
    return status.value.lower().replace("_", " ")
