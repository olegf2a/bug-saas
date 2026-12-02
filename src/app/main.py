from fastapi import FastAPI

from app.api import bug_reports, health
from app.api.body_limit import BodySizeLimitMiddleware
from app.ports import StorageUnavailable

app = FastAPI(title="AI Incident & Bug Triage")
app.add_middleware(BodySizeLimitMiddleware)
app.add_exception_handler(StorageUnavailable, bug_reports.storage_unavailable_handler)
app.include_router(health.router)
app.include_router(bug_reports.router)
