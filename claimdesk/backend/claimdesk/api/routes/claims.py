from typing import Annotated, Literal

from fastapi import APIRouter, Header, Query, Request, UploadFile
from fastapi.responses import FileResponse

from claimdesk.api.deps import CurrentUser, Repository, Service
from claimdesk.api.schemas import (
    ApproveIn,
    ClaimEditIn,
    ClaimIn,
    ClaimOut,
    ClaimPage,
    HistoryOut,
    NoteIn,
)
from claimdesk.db.cursors import claim_cursor
from claimdesk.db.repository import SqlRepository
from claimdesk.domain.exceptions import InvalidTransitionError, NotAllowedError, NotFoundError
from claimdesk.domain.models import Claim, ClaimStatus, Employee, Role
from claimdesk.domain.receipts import MAX_SIZE

router = APIRouter(prefix="/claims", tags=["claims"])


def to_out(repo: SqlRepository, claim: Claim) -> ClaimOut:
    return ClaimOut.build(claim, repo.get_employee(claim.employee_id))


def lines_of(data: ClaimIn) -> list[dict]:
    return [line.model_dump(exclude_none=True) for line in data.lines]


def can_see(user: Employee, owner: Employee) -> bool:
    # the owner, their manager and finance
    return user.id in (owner.id, owner.manager_id) or user.role == Role.FINANCE


def find_claim(repo: SqlRepository, claim_id: int, user: Employee) -> Claim:
    claim = repo.get_claim(claim_id)
    if claim is None or not can_see(user, repo.get_employee(claim.employee_id)):
        # same answer for missing and not yours, so ids can't be guessed
        raise NotFoundError("claim not found")
    return claim


@router.post("", status_code=201)
def create_claim(data: ClaimIn, user: CurrentUser, repo: Repository, service: Service) -> ClaimOut:
    with repo.transaction():
        claim = service.create(user.id, data.title, lines_of(data))
    return to_out(repo, claim)


@router.get("")
def list_claims(
    user: CurrentUser,
    repo: Repository,
    view: Literal["mine", "team", "finance"] = "mine",
    status: ClaimStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: str | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> ClaimPage:
    skip = None
    if view == "mine":
        ids = [user.id]
    elif view == "team":
        if user.role != Role.MANAGER:
            raise NotAllowedError("only managers have a team")
        ids = [member.id for member in repo.get_team(user.id)]
    else:
        if user.role != Role.FINANCE:
            raise NotAllowedError("only finance can see this")
        # all claims except their own
        ids = None
        skip = user.id

    search = q.strip() if q else None
    # fetch one extra row so we know if there's a next page
    found = repo.list_claims(ids, status, limit + 1, cursor, skip, search)
    page = found[:limit]
    next_cursor = claim_cursor(page[-1]) if len(found) > limit else None
    people = repo.get_employees({claim.employee_id for claim in page})
    items = [ClaimOut.build(claim, people[claim.employee_id]) for claim in page]
    return ClaimPage(items=items, next_cursor=next_cursor)


@router.get("/{claim_id}")
def get_claim(claim_id: int, user: CurrentUser, repo: Repository) -> ClaimOut:
    return to_out(repo, find_claim(repo, claim_id, user))


@router.get("/{claim_id}/history")
def get_history(claim_id: int, user: CurrentUser, repo: Repository) -> list[HistoryOut]:
    find_claim(repo, claim_id, user)
    steps = repo.get_history(claim_id)
    people = repo.get_employees({step.actor_id for step in steps})
    history = []
    for step in steps:
        name = people[step.actor_id].name
        history.append(HistoryOut(action=step.action, actor_name=name, note=step.note, at=step.at))
    return history


@router.put("/{claim_id}")
def edit_claim(
    claim_id: int, data: ClaimEditIn, user: CurrentUser, repo: Repository, service: Service
) -> ClaimOut:
    find_claim(repo, claim_id, user)
    with repo.transaction():
        claim = service.edit(claim_id, user.id, data.title, lines_of(data), data.version)
    return to_out(repo, claim)


@router.post("/{claim_id}/lines/{line_id}/receipt")
def upload_receipt(
    claim_id: int,
    line_id: int,
    file: UploadFile,
    user: CurrentUser,
    repo: Repository,
    service: Service,
) -> ClaimOut:
    find_claim(repo, claim_id, user)
    # read one byte more than allowed, so a big file is caught without reading all of it
    data = file.file.read(MAX_SIZE + 1)
    with repo.transaction():
        claim = service.add_receipt(claim_id, line_id, user.id, file.filename or "", data)
    return to_out(repo, claim)


@router.get("/{claim_id}/lines/{line_id}/receipt")
def download_receipt(
    claim_id: int, line_id: int, request: Request, user: CurrentUser, repo: Repository
) -> FileResponse:
    claim = find_claim(repo, claim_id, user)
    for line in claim.lines:
        if line.id == line_id and line.receipt:
            path = request.app.state.files.path(line.receipt.stored_name)
            return FileResponse(
                path,
                media_type=line.receipt.content_type,
                filename=line.receipt.file_name,
                headers={"X-Content-Type-Options": "nosniff"},
            )
    raise NotFoundError("receipt not found")


@router.post("/{claim_id}/submit")
def submit(claim_id: int, user: CurrentUser, repo: Repository, service: Service) -> ClaimOut:
    find_claim(repo, claim_id, user)
    with repo.transaction():
        claim = service.submit(claim_id, user.id)
    return to_out(repo, claim)


@router.post("/{claim_id}/approve")
def approve(
    claim_id: int,
    user: CurrentUser,
    repo: Repository,
    service: Service,
    data: ApproveIn | None = None,
) -> ClaimOut:
    find_claim(repo, claim_id, user)
    version = data.version if data else None
    with repo.transaction():
        claim = service.approve(claim_id, user.id, version)
    return to_out(repo, claim)


@router.post("/{claim_id}/return")
def return_claim(
    claim_id: int, data: NoteIn, user: CurrentUser, repo: Repository, service: Service
) -> ClaimOut:
    find_claim(repo, claim_id, user)
    with repo.transaction():
        claim = service.return_claim(claim_id, user.id, data.note, data.version)
    return to_out(repo, claim)


@router.post("/{claim_id}/reject")
def reject(
    claim_id: int, data: NoteIn, user: CurrentUser, repo: Repository, service: Service
) -> ClaimOut:
    find_claim(repo, claim_id, user)
    with repo.transaction():
        claim = service.reject(claim_id, user.id, data.note, data.version)
    return to_out(repo, claim)


@router.post("/{claim_id}/pay")
def pay(
    claim_id: int,
    user: CurrentUser,
    repo: Repository,
    service: Service,
    idempotency_key: Annotated[str | None, Header(max_length=100)] = None,
) -> ClaimOut:
    find_claim(repo, claim_id, user)
    if idempotency_key and repo.find_payment(user.id, idempotency_key) == claim_id:
        # the same payment again, give back the first answer
        return to_out(repo, repo.get_claim(claim_id))
    try:
        with repo.transaction():
            claim = service.pay(claim_id, user.id, idempotency_key)
    except InvalidTransitionError:
        # maybe a double click already paid it with this key a moment ago
        if not idempotency_key or repo.find_payment(user.id, idempotency_key) != claim_id:
            raise
        claim = repo.get_claim(claim_id)
    return to_out(repo, claim)
