import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, OperationalError
from starlette.exceptions import HTTPException

from claimdesk.domain import exceptions as ex

logger = logging.getLogger("claimdesk.api")

DOMAIN_ERRORS = {
    ex.BadRequestError: (400, "BAD_REQUEST"),
    ex.NotAllowedError: (403, "NOT_ALLOWED"),
    ex.NotFoundError: (404, "NOT_FOUND"),
    ex.DuplicateReceiptError: (409, "DUPLICATE_RECEIPT"),
    ex.InvalidTransitionError: (409, "INVALID_TRANSITION"),
    ex.StaleClaimError: (409, "STALE_CLAIM"),
    ex.BudgetExceededError: (409, "BUDGET_EXCEEDED"),
    ex.InvalidClaimError: (422, "INVALID_CLAIM"),
    ex.PolicyViolationError: (422, "POLICY_VIOLATION"),
    ex.InvalidReceiptError: (422, "INVALID_RECEIPT"),
}

HTTP_CODES = {
    400: "BAD_REQUEST",
    401: "NOT_AUTHENTICATED",
    403: "NOT_ALLOWED",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def error_response(status: int, code: str, message: str, details=None) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details or []}}
    return JSONResponse(body, status_code=status)


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def api_error(request: Request, exc: ApiError):
        return error_response(exc.status, exc.code, exc.message)

    @app.exception_handler(ex.ClaimDeskError)
    def domain_error(request: Request, exc: ex.ClaimDeskError):
        status, code = DOMAIN_ERRORS[type(exc)]
        return error_response(status, code, str(exc))

    @app.exception_handler(RequestValidationError)
    def validation_error(request: Request, exc: RequestValidationError):
        if exc.errors()[0]["type"] == "json_invalid":
            return error_response(400, "BAD_REQUEST", "the body is not valid JSON")
        details = []
        for error in exc.errors():
            details.append({"field": str(error["loc"][-1]), "message": error["msg"]})
        return error_response(422, "VALIDATION_ERROR", "some fields are not valid", details)

    @app.exception_handler(HTTPException)
    def http_error(request: Request, exc: HTTPException):
        code = HTTP_CODES.get(exc.status_code, "ERROR")
        return error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(OperationalError)
    def database_busy(request: Request, exc: OperationalError):
        logger.error("database error", exc_info=exc)
        return error_response(503, "TRY_AGAIN", "the server is busy, please try again")

    @app.exception_handler(DataError)
    def bad_value(request: Request, exc: DataError):
        # eg. a really big number or a NUL char inside a text
        return error_response(422, "VALIDATION_ERROR", "some values are not valid")
