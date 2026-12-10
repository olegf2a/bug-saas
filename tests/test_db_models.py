import subprocess
import sys

from sqlalchemy import Index, UniqueConstraint, create_engine

from app.db.base import Base

_PG = create_engine("postgresql+psycopg://").dialect


def test_bug_reports_columns() -> None:
    table = Base.metadata.tables["bug_reports"]
    assert {c.name for c in table.columns} == {
        "id",
        "kind",
        "source",
        "title",
        "description",
        "severity",
        "stack_trace",
        "external_id",
        "occurred_at",
        "created_at",
        "status",
    }
    assert [c.name for c in table.primary_key.columns] == ["id"]
    for name in ("severity", "stack_trace", "external_id"):
        assert table.c[name].nullable
    for name in (
        "kind",
        "source",
        "title",
        "description",
        "occurred_at",
        "created_at",
        "status",
    ):
        assert not table.c[name].nullable


def test_timestamps_are_timezone_aware_and_created_at_has_server_default() -> None:
    table = Base.metadata.tables["bug_reports"]
    for name in ("occurred_at", "created_at"):
        ddl = table.c[name].type.compile(dialect=_PG)
        assert ddl == "TIMESTAMP WITH TIME ZONE"
    assert table.c.created_at.server_default is not None


def test_no_native_enum_columns() -> None:
    table = Base.metadata.tables["bug_reports"]
    for name in ("kind", "source", "status"):
        assert table.c[name].type.compile(dialect=_PG).startswith("VARCHAR")


def test_unique_constraint_and_index() -> None:
    table = Base.metadata.tables["bug_reports"]
    uniques = [c for c in table.constraints if isinstance(c, UniqueConstraint)]
    assert [[col.name for col in c.columns] for c in uniques] == [
        ["source", "external_id"]
    ]
    indexes = [i for i in table.indexes if isinstance(i, Index)]
    assert [[col.name for col in i.columns] for i in indexes] == [["created_at"]]


def test_importing_db_needs_no_database_url() -> None:
    code = "import app.db, app.db.models, app.db.session, app.adapters.pg_repository"
    env = {"PYTHONPATH": "src", "PATH": ""}
    # Fixed argv list (no shell, no untrusted input): verifies these modules import
    # without needing DATABASE_URL in the process environment.
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
