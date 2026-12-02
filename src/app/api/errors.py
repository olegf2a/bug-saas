from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

_KEPT = ("loc", "msg", "type")


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """422 with only loc, msg and type per error: never `input`, `ctx` or `url`.

    `input` echoes the submitted value and `ctx` can carry values, so both are dropped.
    """
    assert isinstance(exc, RequestValidationError)
    detail: list[dict[str, Any]] = [
        {key: error[key] for key in _KEPT if key in error} for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": detail})
