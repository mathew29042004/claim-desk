from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Request

from claimdesk.api.deps import CurrentUser, Repository
from claimdesk.api.errors import ApiError
from claimdesk.api.schemas import LoginIn, LoginOut, UserOut
from claimdesk.api.security import DUMMY_HASH, check_password, create_token
from claimdesk.domain.models import User
from claimdesk.settings import Settings

router = APIRouter(prefix="/auth", tags=["auth"])


def try_login(user: User | None, password: str, settings: Settings) -> bool:
    if user is None:
        check_password(password, DUMMY_HASH)
        return False

    now = datetime.now(UTC)
    password_ok = check_password(password, user.password_hash)
    if user.locked_until is not None and user.locked_until > now:
        return False
    if password_ok:
        user.failed_logins = 0
        user.locked_until = None
        return True

    user.failed_logins += 1
    if user.failed_logins >= settings.max_failed_logins:
        user.locked_until = now + timedelta(minutes=settings.lock_minutes)
        user.failed_logins = 0
    return False


@router.post("/login")
def login(data: LoginIn, request: Request, repo: Repository) -> LoginOut:
    settings = request.app.state.settings
    with repo.transaction():
        user = repo.get_user(data.email)
        logged_in = try_login(user, data.password, settings)
        if user is not None:
            repo.save_user(user)
    if not logged_in:
        raise ApiError(401, "LOGIN_FAILED", "wrong email or password")

    secret = settings.jwt_secret.get_secret_value()
    token = create_token(user.employee_id, secret, settings.token_minutes)
    employee = repo.get_employee(user.employee_id)
    return LoginOut(access_token=token, user=UserOut.build(employee))


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.build(user)
