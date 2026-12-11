import logging
import time
import uuid

from fastapi import FastAPI, Request

from claimdesk.api.errors import error_response

logger = logging.getLogger("claimdesk.api")


def add_request_logging(app: FastAPI) -> None:
    @app.middleware("http")
    async def log_request(request: Request, call_next):
        request_id = uuid.uuid4().hex
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            # full details only go to the log
            logger.exception("unexpected error id=%s", request_id)
            response = error_response(500, "SERVER_ERROR", "something went wrong")
        response.headers["X-Request-ID"] = request_id

        # log only the path, the stream url has the token in the query
        ms = (time.perf_counter() - start) * 1000
        logger.info(
            "%s %s %s %.1f ms id=%s",
            request.method,
            request.url.path,
            response.status_code,
            ms,
            request_id,
        )
        return response
