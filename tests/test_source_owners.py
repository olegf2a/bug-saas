import pytest

from app.adapters.llm.source_owners import SOURCE_OWNERS
from app.models.bug_report import Source


@pytest.mark.parametrize("source", list(Source))
def test_every_source_has_an_owner(source: Source) -> None:
    owner = SOURCE_OWNERS[source]

    assert isinstance(owner, str)
    assert owner != ""
