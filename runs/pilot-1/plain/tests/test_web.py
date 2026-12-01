import threading
import urllib.error
import urllib.request
from datetime import date
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode

import pytest

from leave.store import Employee, Store
from leave.web import make_handler


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


@pytest.fixture
def server():
    store = Store()
    store.add(Employee("E001", "佐藤", 5.0))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store, lambda: date(2026, 12, 1)))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield store, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def post(base, **form):
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(base + "/apply", data=urlencode(form).encode())
    try:
        opener.open(req)
    except urllib.error.HTTPError as e:
        assert e.code == 303
        return e.headers["Location"]
    raise AssertionError("expected redirect")


def get(base, path="/"):
    with urllib.request.urlopen(base + path) as r:
        return r.read().decode()


def test_page_shows_form_and_balance(server):
    store, base = server
    html = get(base)
    assert "<form" in html and "佐藤" in html and "<td>5</td>" in html


@pytest.mark.parametrize("form,expected", [
    ({"unit": "day", "start": "2026-12-02"}, 4.0),
    ({"unit": "am", "start": "2026-12-02"}, 4.5),
    ({"unit": "pm", "start": "2026-12-02"}, 4.5),
    ({"unit": "range", "start": "2026-12-04", "end": "2026-12-08"}, 2.0),
])
def test_apply_via_web(server, form, expected):
    store, base = server
    loc = post(base, employee="E001", **form)
    assert "msg=" in loc
    assert store.get("E001").balance == expected
    assert "申請しました" in get(base, loc)


@pytest.mark.parametrize("form", [
    {"unit": "day", "start": "2026-11-30"},
    {"unit": "day", "start": "2026-12-05"},
    {"unit": "day", "start": "bad"},
    {"unit": "range", "start": "2026-12-02"},
    {"unit": "range", "start": "2026-12-02", "end": "2026-12-31"},
    {"unit": "xx", "start": "2026-12-02"},
])
def test_apply_errors_via_web(server, form):
    store, base = server
    loc = post(base, employee="E001", **form)
    assert "error=" in loc
    assert store.get("E001").balance == 5.0
    assert 'role="alert"' in get(base, loc)


def test_message_is_escaped(server):
    _, base = server
    html = get(base, "/?error=%3Cscript%3E")
    assert "<script>" not in html and "&lt;script&gt;" in html
