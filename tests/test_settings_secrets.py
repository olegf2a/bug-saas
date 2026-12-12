import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings

# Dummy value (not a real secret) used only to verify Settings redacts it
# from repr/str/logs.
SECRET = "super-secret-password"  # noqa: S105  # pragma: allowlist secret


def test_secret_not_in_repr_str_or_logs(caplog: pytest.LogCaptureFixture) -> None:
    settings = Settings(
        database_url=f"postgresql://user:{SECRET}@host/db",  # type: ignore[arg-type]
        llm_api_key="sk-ant-test-key",  # type: ignore[arg-type]
        llm_model="claude-haiku-4-5",
        llm_timeout_seconds=30,
    )

    assert SECRET not in repr(settings)
    assert SECRET not in str(settings)
    assert "**********" in repr(settings)
    assert "**********" in str(settings)

    logger = logging.getLogger(__name__)
    with caplog.at_level(logging.INFO):
        logger.info("settings=%s", settings)

    assert SECRET not in caplog.text


def test_invalid_database_url_does_not_leak_into_error() -> None:
    """Proves hide_input_in_errors=True keeps the bad input out of the error text.

    The invalid input is a dict (not coercible to SecretStr) whose own text
    representation embeds the secret, so if pydantic ever echoed the raw input
    back into the error message, this test would catch it.
    """
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            database_url={"bad": SECRET},  # type: ignore[arg-type]
            llm_api_key="sk-ant-test-key",  # type: ignore[arg-type]
            llm_model="claude-haiku-4-5",
            llm_timeout_seconds=30,
        )

    assert SECRET not in str(exc_info.value)
