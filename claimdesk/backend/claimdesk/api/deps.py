from collections.abc import Iterator
from typing import Annotated

from fastapi import BackgroundTasks, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from claimdesk.api.errors import ApiError
from claimdesk.api.security import read_token
from claimdesk.db.repository import SqlRepository
from claimdesk.domain.exceptions import NotAllowedError
from claimdesk.domain.models import Employee, Role
from claimdesk.domain.policies import all_policies
from claimdesk.domain.service import ClaimService

bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


def get_repository(session: Annotated[Session, Depends(get_session)]) -> SqlRepository:
    return SqlRepository(session)


def get_delivery(request: Request):
    return request.app.state.delivery


Repository = Annotated[SqlRepository, Depends(get_repository)]


def user_id_from_token(request: Request, token: str | None) -> int:
    secret = request.app.state.settings.jwt_secret.get_secret_value()
    user_id = read_token(token, secret) if token else None
    if user_id is None:
        raise ApiError(401, "NOT_AUTHENTICATED", "please sign in")
    return user_id


def get_current_user(request: Request, repo: Repository, credentials: Credentials) -> Employee:
    token = credentials.credentials if credentials else None
    employee = repo.get_employee(user_id_from_token(request, token))
    if employee is None:
        raise ApiError(401, "NOT_AUTHENTICATED", "please sign in")
    # from now on the database only shows the claims this person may see
    repo.set_user(employee.id)
    return employee


CurrentUser = Annotated[Employee, Depends(get_current_user)]


def get_current_finance(user: CurrentUser) -> Employee:
    if user.role != Role.FINANCE:
        raise NotAllowedError("only finance can do this")
    return user


CurrentFinance = Annotated[Employee, Depends(get_current_finance)]


def get_service(
    request: Request,
    repo: Repository,
    tasks: BackgroundTasks,
    delivery: Annotated[object, Depends(get_delivery)],
) -> ClaimService:
    def notify(notifications):
        repo.add_to_outbox(notifications)
        tasks.add_task(delivery.send, notifications)

    state = request.app.state
    return ClaimService(repo, all_policies(), notify, state.files, state.today)


Service = Annotated[ClaimService, Depends(get_service)]
