from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.exc import DataError, IntegrityError, InterfaceError, OperationalError
from sqlalchemy.orm import Session

from app.adapters.pg_repository import PgReportRepository
from app.models.bug_report import BugReportCreate, Kind, Source
from app.ports import StorageUnavailable


class BrokenSession:
    """Stub Session whose every call fails like an unreachable database."""

    def _boom(self, *args: Any, **kwargs: Any) -> Any:
        raise OperationalError(
            "INSERT secret-title", {"p": "secret-title"}, Exception("down")
        )

    scalars = get = commit = _boom


def _repo() -> PgReportRepository:
    broken: Session = BrokenSession()  # type: ignore[assignment]
    return PgReportRepository(broken)


def _create() -> BugReportCreate:
    return BugReportCreate(
        kind=Kind.BUG,
        source=Source.SENTRY,
        title="secret-title",
        description="d",
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_add_translates_driver_error() -> None:
    with pytest.raises(StorageUnavailable) as info:
        _repo().add(_create())
    assert "secret-title" not in str(info.value)
    assert info.value.__cause__ is None


def test_get_translates_driver_error() -> None:
    with pytest.raises(StorageUnavailable):
        _repo().get(uuid4())


def test_commit_translates_driver_error() -> None:
    with pytest.raises(StorageUnavailable):
        _repo().commit()


def test_commit_delegates_to_session() -> None:
    class Ok:
        committed = 0

        def commit(self) -> None:
            self.committed += 1

    ok = Ok()
    session: Session = ok  # type: ignore[assignment]
    PgReportRepository(session).commit()
    assert ok.committed == 1


@pytest.mark.parametrize("error_type", [DataError, IntegrityError])
def test_non_connectivity_errors_propagate(error_type: type[Exception]) -> None:
    class Bad:
        def commit(self) -> None:
            raise error_type("stmt", {}, Exception("bad"))

    session: Session = Bad()  # type: ignore[assignment]
    with pytest.raises(error_type) as info:
        PgReportRepository(session).commit()
    assert not isinstance(info.value, StorageUnavailable)


def test_interface_error_translated() -> None:
    class Bad:
        def commit(self) -> None:
            raise InterfaceError("stmt", {}, Exception("closed"))

    session: Session = Bad()  # type: ignore[assignment]
    with pytest.raises(StorageUnavailable):
        PgReportRepository(session).commit()
