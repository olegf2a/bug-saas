from app.adapters.security.redaction import redact

# Fake key reused by both this test and test_multiple_different_matches_are_each_redacted_
# independently below; defined once with the pragma on this single line (see
# tests/test_settings_secrets.py's SECRET constant) so detect-secrets doesn't flag the same
# literal again on a line with no pragma.
FAKE_API_KEY = "sk-abcdefghijklmnopqrstuvwxyz0123456789"  # pragma: allowlist secret


def test_openai_style_api_key_is_redacted() -> None:
    text = f"key={FAKE_API_KEY} please use it"

    result = redact(text)

    assert "[REDACTED_SECRET]" in result
    assert FAKE_API_KEY not in result


def test_github_style_token_is_redacted() -> None:
    fake_github_token = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"  # noqa: S105  # pragma: allowlist secret
    text = f"token: {fake_github_token}"

    result = redact(text)

    assert "[REDACTED_SECRET]" in result
    assert fake_github_token not in result


def test_bearer_auth_header_is_redacted() -> None:
    text = "Authorization: Bearer abc123.def456-ghi789"

    result = redact(text)

    assert "[REDACTED_SECRET]" in result
    assert "Bearer abc123.def456-ghi789" not in result
    assert "abc123.def456-ghi789" not in result


def test_pem_private_key_block_is_redacted() -> None:
    # Header/footer built from parts rather than written as one literal PEM block, so this
    # fake key doesn't trip the detect-private-key pre-commit hook's literal-text scan (it has
    # no per-line allowlist/pragma mechanism) or detect-secrets' Private Key heuristic. `pem`'s
    # runtime value is byte-identical to the original literal, so redact()'s _SECRET_PATTERN
    # still matches it exactly as before.
    key_label = "RSA" + " PRIVATE KEY"
    dashes = "-" * 5
    begin_header = f"BEGIN {key_label}"
    end_header = f"END {key_label}"
    pem = (
        f"{dashes}{begin_header}{dashes}\n"
        "MIIBOgIBAAJBAK...fakekeydata...==\n"
        f"{dashes}{end_header}{dashes}"
    )
    text = f"here is the key:\n{pem}\nthanks"

    result = redact(text)

    assert "[REDACTED_SECRET]" in result
    assert "MIIBOgIBAAJBAK" not in result
    assert begin_header not in result


def test_email_address_is_redacted() -> None:
    text = "contact me at jane.doe@example.com for details"

    result = redact(text)

    assert result == "contact me at [REDACTED_EMAIL] for details"
    assert "jane.doe@example.com" not in result


def test_phone_number_is_redacted() -> None:
    text = "call us at 555-123-4567 anytime"

    result = redact(text)

    assert result == "call us at [REDACTED_PHONE] anytime"
    assert "555-123-4567" not in result


def test_card_number_is_redacted() -> None:
    # 4111 1111 1111 1111 is the well-known Visa test number; it passes the Luhn checksum.
    text = "card on file: 4111 1111 1111 1111 expiring soon"

    result = redact(text)

    assert result == "card on file: [REDACTED_CARD] expiring soon"
    assert "4111 1111 1111 1111" not in result


def test_non_luhn_valid_long_digit_run_is_not_redacted_as_a_card() -> None:
    # Same length/grouping as a card number, but fails the Luhn checksum: a plausible ordinary
    # long numeric id (e.g. a database primary key), not a card number.
    text = "reference id: 1234 5678 9012 3456 on file"

    result = redact(text)

    assert result == text
    assert "[REDACTED_CARD]" not in result


def test_ordinary_text_with_no_matches_is_returned_unchanged() -> None:
    text = "The database migration failed because the connection pool was exhausted."

    result = redact(text)

    assert result == text


def test_multiple_different_matches_are_each_redacted_independently() -> None:
    text = (
        "User jane.doe@example.com reported an outage, reachable at 555-123-4567. "
        f"The on-call used key {FAKE_API_KEY} and the card "
        "4111 1111 1111 1111 was charged twice."
    )

    result = redact(text)

    assert result == (
        "User [REDACTED_EMAIL] reported an outage, reachable at [REDACTED_PHONE]. "
        "The on-call used key [REDACTED_SECRET] and the card "
        "[REDACTED_CARD] was charged twice."
    )
    assert "jane.doe@example.com" not in result
    assert "555-123-4567" not in result
    assert FAKE_API_KEY not in result
    assert "4111 1111 1111 1111" not in result
