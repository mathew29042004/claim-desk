import functools
import logging
import time
from contextlib import contextmanager

logger = logging.getLogger("claimdesk.audit")


@contextmanager
def timed(name):
    # logs how long it took and if it passed or failed
    start = time.perf_counter()
    result = "ok"
    try:
        yield
    except Exception as exc:
        result = f"failed: {type(exc).__name__}"
        raise
    finally:
        ms = (time.perf_counter() - start) * 1000
        logger.info("%s %s (%.1f ms)", name, result, ms)


def audit(func):
    # not logging the args on purpose, they have the claim details
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with timed(func.__name__):
            return func(*args, **kwargs)

    return wrapper
