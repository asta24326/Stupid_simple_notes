import sentry_sdk

from app.observability.sentry_setup import init_sentry, remove_private_data


def test_init_sentry_does_nothing_without_a_dsn(monkeypatch):
    """No DSN: the SDK is not started, the app does not depend on the tracker."""
    calls = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **options: calls.append(options))

    started = init_sentry("", "local", "")

    assert started is False
    assert calls == []


def test_init_sentry_starts_the_sdk_with_the_privacy_options(monkeypatch):
    """With a DSN the SDK starts, and every option that keeps the note text out is set."""
    calls = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **options: calls.append(options))

    started = init_sentry("http://key@tracker:8000/1", "production", "a1b2c3d")

    assert started is True
    options = calls[0]
    assert options["dsn"] == "http://key@tracker:8000/1"
    assert options["environment"] == "production"
    assert options["release"] == "a1b2c3d"
    assert options["data_collection"]["user_info"] is False
    assert options["data_collection"]["cookies"] == {"mode": "off"}
    assert options["data_collection"]["http_headers"]["request"]["mode"] == "allowlist"
    assert options["data_collection"]["http_bodies"] == []
    assert options["data_collection"]["stack_frame_variables"] is False
    assert options["include_local_variables"] is False
    assert options["max_request_body_size"] == "never"
    assert options["before_send"] is remove_private_data


def test_init_sentry_passes_no_release_when_it_is_empty(monkeypatch):
    """An empty release from the settings means "no release", not an empty string."""
    calls = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **options: calls.append(options))

    init_sentry("http://key@tracker:8000/1", "local", "")

    assert calls[0]["release"] is None


def test_init_sentry_turns_off_events_made_from_log_lines(monkeypatch):
    """A report is sent only by an explicit call, never because some code logged an error."""
    calls = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **options: calls.append(options))

    init_sentry("http://key@tracker:8000/1", "local", "")

    (logging_integration,) = calls[0]["integrations"]
    assert logging_integration._handler is None


def test_remove_private_data_removes_the_body_and_the_cookies():
    """The body holds the note text, the cookies hold the session: neither may leave the app."""
    event = {"request": {"data": {"text": "a note"}, "cookies": {"session": "abc"}, "url": "http://x/api/notes"}}

    result = remove_private_data(event, {})

    assert "data" not in result["request"]
    assert "cookies" not in result["request"]
    assert result["request"]["url"] == "http://x/api/notes"


def test_remove_private_data_keeps_only_the_safe_headers():
    """A white list: a header that is not named as safe is removed, whatever its name."""
    headers = {"Authorization": "Bearer secret", "Cookie": "session=abc", "User-Agent": "curl", "X-Request-Id": "r-1"}
    event = {"request": {"headers": headers}}

    result = remove_private_data(event, {})

    assert result["request"]["headers"] == {"User-Agent": "curl", "X-Request-Id": "r-1"}


def test_remove_private_data_lets_an_event_without_a_request_through():
    """Errors outside a request (startup, background code) have no request part."""
    event = {"message": "something happened"}

    assert remove_private_data(event, {}) == event


def test_remove_private_data_leaves_no_note_text_in_the_event():
    """The text of a note is in the body and may be in a header: after the filter it is nowhere."""
    event = {"request": {"data": {"text": "a private note"}, "headers": {"X-Custom": "a private note"}}}

    result = remove_private_data(event, {})

    assert "a private note" not in str(result)
