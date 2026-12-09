from typing import Any, cast

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

_KEPT = ("loc", "msg", "type")


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """422 with only loc, msg and type per error: never `input`, `ctx` or `url`.

    `input` echoes the submitted value and `ctx` can carry values, so both are dropped.
    """
    # FastAPI's handler signature requires the base Exception type, but this handler
    # is only ever registered for RequestValidationError (see main.py); cast (rather
    # than an `assert`, which is stripped under `-O`) narrows the type for mypy.
    validation_exc = cast(RequestValidationError, exc)
    detail: list[dict[str, Any]] = [
        {key: error[key] for key in _KEPT if key in error}
        for error in validation_exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": detail})
