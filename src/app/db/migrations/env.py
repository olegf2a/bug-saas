from alembic import context
from sqlalchemy import create_engine

from app.core.config import get_settings
from app.db.base import Base
from app.db.models import (  # noqa: F401  (registers the tables on Base.metadata)
    BugReportRow,
    KnowledgeChunkRow,
    KnowledgeDocumentRow,
)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url.get_secret_value(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(get_settings().database_url.get_secret_value())
    with engine.connect() as connection:
        # Pin alembic_version to the connection's own current (first-on-search_path) schema
        # instead of letting it resolve via search_path. Migration 0002 needs `public` on the
        # search_path too (pgvector's CREATE EXTENSION installs the `vector` type there), but
        # that same fallback would otherwise let an unqualified `alembic_version` lookup find
        # a *different* schema's version row (e.g. `public`'s, already at head from a prior
        # run) and wrongly skip migrating a brand-new throwaway test schema — see
        # `tests/integration/conftest.py`'s `pg_schema` fixture and `context/conventions.md`.
        schema = connection.exec_driver_sql("SELECT current_schema()").scalar()
        # SQLAlchemy 2.0 "begin once": the query above auto-begins a transaction on this
        # connection. Close it here (nothing was written, so commit/rollback are equivalent)
        # so `context.begin_transaction()` below starts and commits its own transaction,
        # instead of treating this connection's transaction as caller-owned and silently
        # never committing it (which discarded every migration's DDL under `engine.dispose()`
        # with no error raised, until this line was added).
        connection.rollback()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            version_table_schema=schema,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
