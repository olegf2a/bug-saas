from collections.abc import Callable, Generator
from typing import cast
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.adapters.pg_repository import PgReportRepository
from app.api import bug_reports
from app.api.bug_reports import get_repository
from app.ports import ReportRepository


def _gen() -> Generator[ReportRepository]:
    return cast(Generator[ReportRepository], get_repository())


class _Session:
    def __init__(self) -> None:
        self.closed = 0
        self.got: list[object] = []

    def get(self, entity: object, key: object) -> None:
        self.got.append(key)

    def close(self) -> None:
        self.closed += 1


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> _Session:
    fake = _Session()

    def factory() -> Callable[[], Session]:
        return lambda: fake  # type: ignore[return-value]

    monkeypatch.setattr(bug_reports, "get_session_factory", factory)
    return fake


def test_yields_pg_repository_and_closes_session_after_use(session: _Session) -> None:
    gen = _gen()
    repo = next(gen)
    assert isinstance(repo, PgReportRepository)
    key = uuid4()
    assert repo.get(key) is None  # lookup goes through the wrapped session
    assert session.got == [key]
    assert session.closed == 0
    with pytest.raises(StopIteration):
        next(gen)
    assert session.closed == 1


def test_closes_session_when_generator_is_closed(session: _Session) -> None:
    gen = _gen()
    next(gen)
    gen.close()
    assert session.closed == 1


def test_closes_session_when_error_is_thrown_in(session: _Session) -> None:
    gen = _gen()
    next(gen)
    with pytest.raises(RuntimeError):
        gen.throw(RuntimeError("boom"))
    assert session.closed == 1
