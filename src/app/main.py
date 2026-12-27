from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.adapters.observability.middleware import TracingMiddleware
from app.api import agents, bug_reports, errors, health, knowledge, triage
from app.api.body_limit import BodySizeLimitMiddleware
from app.core.config import get_settings
from app.ports import (
    LLMContractError,
    LLMTransportError,
    StorageUnavailable,
    ToolExecutionTransportError,
)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Fail fast on missing configuration; does not connect to the database."""
    try:
        get_settings()
    except ValidationError:
        raise RuntimeError(
            "Invalid configuration: required environment variable DATABASE_URL is not set"
        ) from None
    yield


app = FastAPI(title="AI Incident & Bug Triage", lifespan=lifespan)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(TracingMiddleware)
app.add_exception_handler(StorageUnavailable, bug_reports.storage_unavailable_handler)
app.add_exception_handler(RequestValidationError, errors.validation_error_handler)
app.add_exception_handler(LLMContractError, triage.llm_error_handler)
app.add_exception_handler(LLMTransportError, triage.llm_error_handler)
app.add_exception_handler(
    ToolExecutionTransportError, agents.tool_execution_transport_error_handler
)
app.include_router(health.router)
app.include_router(bug_reports.router)
app.include_router(triage.router)
app.include_router(knowledge.router)
app.include_router(agents.router)
