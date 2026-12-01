"""C-001 有給休暇の申請：受入テスト（具体例 EX-001〜EX-027）。

前提（特に断らない限り）：今日は2026-12-01（火）、E001（佐藤）の残日数は5.0日、申請なし。
実装がない状態でも収集できるよう、leave はテストの中で import する。
"""
import io
import importlib
from datetime import date
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

import pytest

TODAY = date(2026, 12, 1)


def mods():
    service = importlib.import_module("leave.service")
    store = importlib.import_module("leave.store")
    return service, store


def make(balance=5.0, today=TODAY):
    service, store_mod = mods()
    store = store_mod.Store()
    store.add(store_mod.Employee("E001", "佐藤", balance))
    svc = service.LeaveService(store, today=today)
    return svc, store, service.LeaveError


def bal(store):
    return store.get("E001").balance


def D(y, m, d):
    return date(y, m, d)


# ---------------------------------------------------------------- 正常系

def test_EX_001_one_day():
    svc, store, _ = make()
    svc.apply("E001", D(2026, 12, 2))
    assert bal(store) == pytest.approx(4.0)


def test_EX_002_half_day_am():
    svc, store, _ = make()
    svc.apply("E001", D(2026, 12, 3), unit="am")
    assert bal(store) == pytest.approx(4.5)


def test_EX_003_am_and_pm_same_day():
    svc, store, _ = make()
    svc.apply("E001", D(2026, 12, 3), unit="am")
    svc.apply("E001", D(2026, 12, 3), unit="pm")
    assert bal(store) == pytest.approx(4.0)


def test_EX_004_period_excludes_weekend():
    svc, store, _ = make()
    svc.apply("E001", D(2026, 12, 4), end=D(2026, 12, 8))
    assert bal(store) == pytest.approx(2.0)


def test_EX_005_period_excludes_holiday():
    svc, store, _ = make()
    svc.apply("E001", D(2027, 1, 8), end=D(2027, 1, 12))
    assert bal(store) == pytest.approx(3.0)


def test_EX_006_period_single_day():
    svc, store, _ = make()
    svc.apply("E001", D(2026, 12, 7), end=D(2026, 12, 7))
    assert bal(store) == pytest.approx(4.0)


# ---------------------------------------------------------------- 残日数

def test_EX_007_insufficient_balance_keeps_state():
    svc, store, LeaveError = make(balance=2.0)
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 7), end=D(2026, 12, 9))
    assert bal(store) == pytest.approx(2.0)
    # 申請済みの日が増えていない：同じ日を改めて申請できる
    svc.apply("E001", D(2026, 12, 7))
    assert bal(store) == pytest.approx(1.0)


def test_EX_008_balance_exactly_used_up():
    svc, store, _ = make(balance=3.0)
    svc.apply("E001", D(2026, 12, 7), end=D(2026, 12, 9))
    assert bal(store) == pytest.approx(0.0)


def test_EX_009_half_remaining_cannot_take_full_day():
    svc, store, LeaveError = make(balance=0.5)
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 2))
    assert bal(store) == pytest.approx(0.5)


def test_EX_010_half_remaining_can_take_half_day():
    svc, store, _ = make(balance=0.5)
    svc.apply("E001", D(2026, 12, 2), unit="pm")
    assert bal(store) == pytest.approx(0.0)


# ---------------------------------------------------------------- 重複

def test_EX_011_am_overlaps_full_day():
    svc, store, LeaveError = make()
    svc.apply("E001", D(2026, 12, 2))
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 2), unit="am")
    assert bal(store) == pytest.approx(4.0)


def test_EX_012_am_twice():
    svc, store, LeaveError = make()
    svc.apply("E001", D(2026, 12, 3), unit="am")
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 3), unit="am")
    assert bal(store) == pytest.approx(4.5)


def test_EX_013_full_day_overlaps_am():
    svc, store, LeaveError = make()
    svc.apply("E001", D(2026, 12, 3), unit="am")
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 3))
    assert bal(store) == pytest.approx(4.5)


def test_EX_014_overlaps_period():
    svc, store, LeaveError = make()
    svc.apply("E001", D(2026, 12, 7), end=D(2026, 12, 9))
    assert bal(store) == pytest.approx(2.0)
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 8))
    assert bal(store) == pytest.approx(2.0)
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 9), end=D(2026, 12, 10))
    assert bal(store) == pytest.approx(2.0)


def test_EX_015_next_day_after_period_is_ok():
    svc, store, _ = make()
    svc.apply("E001", D(2026, 12, 4), end=D(2026, 12, 8))
    assert bal(store) == pytest.approx(2.0)
    svc.apply("E001", D(2026, 12, 9))
    assert bal(store) == pytest.approx(1.0)


# ---------------------------------------------------------------- 日付

def test_EX_016_past_date():
    svc, store, LeaveError = make()
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 11, 30))
    assert bal(store) == pytest.approx(5.0)


def test_EX_017_period_starting_in_past():
    svc, store, LeaveError = make()
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 11, 30), end=D(2026, 12, 2))
    assert bal(store) == pytest.approx(5.0)


def test_EX_018_today_is_allowed():
    svc, store, _ = make()
    svc.apply("E001", D(2026, 12, 1))
    assert bal(store) == pytest.approx(4.0)


def test_EX_019_end_before_start():
    svc, store, LeaveError = make()
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 9), end=D(2026, 12, 7))
    assert bal(store) == pytest.approx(5.0)


def test_EX_020_weekend_only_period():
    svc, store, LeaveError = make()
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 5), end=D(2026, 12, 6))
    assert bal(store) == pytest.approx(5.0)


@pytest.mark.parametrize("day,unit", [
    (D(2026, 12, 5), "day"), (D(2026, 12, 5), "am"), (D(2026, 12, 5), "pm"),
    (D(2027, 1, 11), "day"), (D(2027, 1, 11), "am"), (D(2027, 1, 11), "pm"),
])
def test_EX_021_holiday_single_or_half(day, unit):
    svc, store, LeaveError = make()
    with pytest.raises(LeaveError):
        svc.apply("E001", day, unit=unit)
    assert bal(store) == pytest.approx(5.0)


# ---------------------------------------------------------------- 入力

def test_EX_022_unknown_employee():
    svc, store, LeaveError = make()
    with pytest.raises(LeaveError):
        svc.apply("E999", D(2026, 12, 2))
    assert bal(store) == pytest.approx(5.0)


@pytest.mark.parametrize("kwargs", [
    {"unit": "xx"},
    {"unit": "am", "end": D(2026, 12, 4)},
])
def test_EX_023_invalid_unit(kwargs):
    svc, store, LeaveError = make()
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2026, 12, 2), **kwargs)
    assert bal(store) == pytest.approx(5.0)


def test_EX_024_date_beyond_holiday_data():
    svc, store, LeaveError = make()
    with pytest.raises(LeaveError):
        svc.apply("E001", D(2028, 1, 5))
    assert bal(store) == pytest.approx(5.0)


# ---------------------------------------------------------------- Web

def call(app, method, path, form=None):
    environ = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = path
    body = urlencode(form or {}).encode("utf-8")
    environ["CONTENT_TYPE"] = "application/x-www-form-urlencoded"
    environ["CONTENT_LENGTH"] = str(len(body))
    environ["wsgi.input"] = io.BytesIO(body)
    status = {}

    def start_response(s, headers, exc_info=None):
        status["s"] = s
        status["h"] = headers

    chunks = app(environ, start_response)
    try:
        text = b"".join(chunks).decode("utf-8")
    finally:
        if hasattr(chunks, "close"):
            chunks.close()
    return status["s"], text


def make_app(balance=5.0):
    svc, store, _ = make(balance=balance)
    web = importlib.import_module("leave.web")
    return web.create_app(svc), store


def test_EX_025_top_page_shows_form_and_balance():
    app, _ = make_app()
    status, text = call(app, "GET", "/")
    assert status.startswith("200")
    assert "<form" in text
    for name in ("employee_id", "start", "unit", "end"):
        assert f'name="{name}"' in text
    for value in ("day", "am", "pm", "period"):
        assert f'value="{value}"' in text
    assert "E001" in text
    assert "5.0" in text


def test_EX_026_web_apply_success():
    app, store = make_app()
    status, text = call(app, "POST", "/apply",
                        {"employee_id": "E001", "start": "2026-12-02", "unit": "day"})
    assert bal(store) == pytest.approx(4.0)
    assert "エラー" not in text
    assert "4.0" in text


def test_EX_027_web_apply_insufficient_shows_error():
    app, store = make_app(balance=0.5)
    status, text = call(app, "POST", "/apply",
                        {"employee_id": "E001", "start": "2026-12-02", "unit": "day"})
    assert bal(store) == pytest.approx(0.5)
    assert "エラー" in text
    assert "0.5" in text
