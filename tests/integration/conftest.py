import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.db.session import get_engine, get_session_factory
from app.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]


def _clear_caches() -> None:
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


@pytest.fixture(scope="session")
def pg_schema() -> Iterator[str]:
    """Migrate a throwaway schema on the real database and point the app at it.

    Nothing in `public` (or any pre-existing schema) is touched: the schema is named
    `it_<uuid>`, selected through `options=-csearch_path=<schema>` in the URL, and dropped
    at teardown. Skips when DATABASE_URL is unset.
    """
    base = os.environ.get("DATABASE_URL")
    if not base:
        pytest.skip("DATABASE_URL is not set; integration tests need a real PostgreSQL")
    schema = f"it_{uuid4().hex}"
    admin = create_engine(base)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    # `public` stays on the search_path (after the throwaway schema) because
    # `CREATE EXTENSION vector` (migration 0002) installs the `vector` type into `public`
    # (extensions are database-wide, not per-schema); without `public` here, an unqualified
    # `VECTOR(...)` column in a migration run against this throwaway schema fails to resolve
    # the type even though the extension exists.
    scoped = make_url(base).update_query_dict(
        {"options": f"-csearch_path={schema},public"}
    )
    os.environ["DATABASE_URL"] = scoped.render_as_string(hide_password=False)
    _clear_caches()
    try:
        cfg = Config(str(REPO_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(REPO_ROOT / "src/app/db/migrations"))
        command.upgrade(cfg, "head")
        yield schema
    finally:
        get_engine().dispose()
        os.environ["DATABASE_URL"] = base
        _clear_caches()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


@pytest.fixture
def engine(pg_schema: str) -> Engine:
    return get_engine()


@pytest.fixture
def client(pg_schema: str) -> Iterator[TestClient]:
    """The real app with the real repository dependency (no override)."""
    with TestClient(app) as test_client:
        yield test_client
