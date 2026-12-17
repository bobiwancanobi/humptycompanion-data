import email.message
import io
import urllib.error

import pytest

from humptycompanion_data import sources


def http_error(code, retry_after=None):
    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError("https://x", code, "error", headers, None)


@pytest.fixture
def fake(monkeypatch):
    """Replaces urlopen with a queue of outcomes and sleep with a recorder."""
    state = {"outcomes": [], "waits": []}

    def urlopen(request, timeout):
        outcome = state["outcomes"].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return io.BytesIO(outcome)

    monkeypatch.setattr(sources.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(sources.time, "sleep", state["waits"].append)
    return state


def test_server_errors_are_retried_with_backoff(fake):
    fake["outcomes"] = [http_error(503), urllib.error.URLError("reset"), b'{"ok": 1}']
    assert sources.fetch_json("https://x") == {"ok": 1}
    assert fake["waits"] == [30, 60]


def test_retry_after_header_is_honored(fake):
    fake["outcomes"] = [http_error(429, retry_after="5"), b"data"]
    assert sources.fetch_bytes("https://x") == b"data"
    assert fake["waits"] == [5]


def test_client_errors_fail_at_once(fake):
    fake["outcomes"] = [http_error(404)]
    with pytest.raises(urllib.error.HTTPError):
        sources.fetch_bytes("https://x")
    assert fake["waits"] == []


def test_gives_up_after_the_last_retry(fake):
    fake["outcomes"] = [http_error(503)] * 4
    with pytest.raises(urllib.error.HTTPError):
        sources.fetch_bytes("https://x")
    assert fake["waits"] == [30, 60, 120]
