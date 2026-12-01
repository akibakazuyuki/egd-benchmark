"""画面からの申請。要件 7.2, 7.3, 7.5, 7.7。"""
from datetime import date

import pytest

from leave.store import Employee, Store
from leave.web import create_app
from webutil import call

TODAY = date(2026, 12, 1)


@pytest.fixture
def env():
    store = Store()
    store.add(Employee("E001", "佐藤", 5.0))
    return store, create_app(store, today=TODAY)


def post(app, **form):
    return call(app, method="POST", path="/apply", form=form)


def test_apply_single_day(env):  # 7.2
    store, app = env
    status, _, body = post(app, employee="E001", unit="day", start="2026-12-02")
    assert status == 200
    assert "申請しました" in body
    assert '<strong id="balance">4日</strong>' in body
    assert store.get("E001").balance == 4.0


def test_apply_half_day_and_period(env):  # 7.2, 7.7
    store, app = env
    post(app, employee="E001", unit="am", start="2026-12-03")
    status, _, body = post(app, employee="E001", unit="period", start="2026-12-07", end="2026-12-09")
    assert status == 200
    assert '<strong id="balance">1.5日</strong>' in body
    assert "2026-12-07 〜 2026-12-09" in body
    assert [r.unit for r in store.records_of("E001")] == ["am", "period"]


def test_end_ignored_for_non_period_units(env):
    store, app = env
    status, _, _ = post(app, employee="E001", unit="day", start="2026-12-02", end="2026-12-04")
    assert status == 200
    assert store.get("E001").balance == 4.0


def test_rejection_shows_reason_and_keeps_balance(env):  # 7.3, 7.7
    store, app = env
    status, _, body = post(app, employee="E001", unit="day", start="2026-12-05")
    assert status == 422
    assert "土日・祝日は申請できません" in body
    assert '<strong id="balance">5日</strong>' in body
    assert store.get("E001").balance == 5.0
    status, _, body = post(app, employee="E001", unit="period", start="2026-12-07", end="2026-12-14")
    assert status == 422 and "残日数が足りません" in body
    assert store.records_of("E001") == []


def test_same_rules_as_service_overlap(env):  # 7.7
    _, app = env
    post(app, employee="E001", unit="am", start="2026-12-03")
    status, _, body = post(app, employee="E001", unit="am", start="2026-12-03")
    assert status == 422 and "重なっています" in body
    status, _, _ = post(app, employee="E001", unit="pm", start="2026-12-03")
    assert status == 200


@pytest.mark.parametrize(
    "form",
    [
        {"employee": "E001", "unit": "day", "start": ""},
        {"employee": "E001", "unit": "day"},
        {"employee": "E001", "unit": "day", "start": "2026/12/02"},
        {"employee": "E001", "unit": "day", "start": "2026-02-30"},
        {"employee": "E001", "unit": "period", "start": "2026-12-07", "end": ""},
        {"employee": "E001", "unit": "period", "start": "2026-12-07", "end": "abc"},
    ],
)
def test_invalid_or_missing_date_is_400(env, form):  # 7.5
    store, app = env
    status, _, body = post(app, **form)
    assert status == 400
    assert "日付" in body
    assert store.get("E001").balance == 5.0
    assert store.records_of("E001") == []


def test_unknown_employee_and_unit_are_rejected(env):
    store, app = env
    status, _, body = post(app, employee="E999", unit="day", start="2026-12-02")
    assert status == 422 and "従業員が見つかりません" in body
    status, _, body = post(app, employee="E001", unit="xx", start="2026-12-02")
    assert status == 422 and "単位" in body
    assert store.get("E001").balance == 5.0


def test_html_escaped_in_error(env):
    _, app = env
    status, _, body = post(app, employee="<script>", unit="day", start="2026-12-02")
    assert "<script>" not in body and "&lt;script&gt;" in body


def test_get_on_apply_not_allowed(env):
    _, app = env
    assert call(app, path="/apply")[0] == 405
