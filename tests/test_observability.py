from observability.logging import configure_logging, new_request_id, redact


def test_redact_secrets():
    payload = {"token": "secret", "nested": {"api_key": "x", "ok": 1}}
    cleaned = redact(payload)
    assert cleaned["token"] == "[redacted]"
    assert cleaned["nested"]["api_key"] == "[redacted]"
    assert cleaned["nested"]["ok"] == 1


def test_request_id_and_logging_config():
    configure_logging(level="WARNING", json_logs=True)
    assert len(new_request_id()) == 16
