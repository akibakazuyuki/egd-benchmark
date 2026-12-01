"""C-001 ユニットテスト（祝日、日数計算、不変条件、Web入力）。"""
import io
import random
from datetime import date, timedelta
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

import pytest

from leave.holidays import HOLIDAYS, is_day_off
from leave.service import LeaveError, LeaveService
from leave.store import Employee, Store
from leave.web import create_app

TODAY = date(2026, 12, 1)


def make(balance=5.0, today=TODAY):
    store = Store()
    store.add(Employee("E001", "佐藤", balance))
    return LeaveService(store, today=today), store


def test_holiday_counts_and_substitutes():
    assert len([d for d in HOLIDAYS if d.year == 2026]) == 18
    assert len([d for d in HOLIDAYS if d.year == 2027]) == 17
    assert date(2026, 5, 6) in HOLIDAYS      # 振替休日
    assert date(2026, 9, 22) in HOLIDAYS     # 国民の休日
    assert date(2027, 3, 22) in HOLIDAYS     # 振替休日
    assert is_day_off(date(2026, 12, 5)) and not is_day_off(date(2026, 12, 4))


def test_year_end_counts_as_workdays():
    # AS-001：年末年始は国民の祝日以外は数える。12/28(月)〜1/4(月)：28,29,30,31,1/4 の5日
    svc, store = make(balance=10.0)
    req = svc.apply("E001", date(2026, 12, 28), end=date(2027, 1, 4))
    assert req.days == 5.0
    assert store.get("E001").balance == pytest.approx(5.0)


def test_period_with_golden_week_like_holidays():
    svc, store = make(balance=10.0, today=date(2027, 4, 1))
    # 2027-04-28(水)〜05-06(木)：28,30,5/6 の3日（4/29、5/3〜5/5 は祝日、5/1・5/2 は土日）
    assert svc.apply("E001", date(2027, 4, 28), end=date(2027, 5, 6)).days == 3.0


def test_period_ending_in_unsupported_year_is_rejected():
    svc, store = make()
    with pytest.raises(LeaveError):
        svc.apply("E001", date(2027, 12, 27), end=date(2028, 1, 5))
    assert store.get("E001").balance == 5.0


def test_non_date_is_rejected():
    svc, _ = make()
    with pytest.raises(LeaveError):
        svc.apply("E001", "2026-12-02")


def test_period_overlapping_half_day_is_rejected():
    svc, store = make()
    svc.apply("E001", date(2026, 12, 8), unit="pm")
    with pytest.raises(LeaveError):
        svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    assert store.get("E001").balance == 4.5


def test_employees_are_independent():
    svc, store = make()
    store.add(Employee("E002", "鈴木", 1.0))
    svc.apply("E001", date(2026, 12, 2))
    svc.apply("E002", date(2026, 12, 2))
    assert store.get("E002").balance == 0.0


def test_invariants_random_operations():
    """不変条件：残日数>=0、残日数+消費合計=初期値、同じ枠の重複なし、失敗時は状態不変。"""
    rng = random.Random(1)
    for _ in range(50):
        initial = rng.choice([0.0, 0.5, 1.0, 3.0, 5.0, 20.0])
        svc, store = make(balance=initial)
        emp = store.get("E001")
        for _ in range(30):
            start = TODAY + timedelta(days=rng.randint(-3, 60))
            kind = rng.choice(["day", "am", "pm", "period", "bad"])
            before = (emp.balance, set(emp.taken), len(store.requests))
            try:
                if kind == "period":
                    svc.apply("E001", start, end=start + timedelta(days=rng.randint(-2, 10)))
                else:
                    svc.apply("E001", start, unit=kind)
            except LeaveError:
                assert (emp.balance, emp.taken, len(store.requests)) == before
            assert emp.balance >= 0
            used = sum(r.days for r in store.requests)
            assert emp.balance + used == pytest.approx(initial)
            assert len(emp.taken) * 0.5 == pytest.approx(used)


def _post(app, form):
    environ = {}
    setup_testing_defaults(environ)
    body = urlencode(form).encode()
    environ.update(REQUEST_METHOD="POST", PATH_INFO="/apply",
                   CONTENT_LENGTH=str(len(body)), wsgi_input=None)
    environ["wsgi.input"] = io.BytesIO(body)
    out = {}
    text = b"".join(app(environ, lambda s, h: out.setdefault("s", s))).decode()
    return out["s"], text


def test_web_period_and_bad_date():
    svc, store = make()
    app = create_app(svc)
    status, text = _post(app, {"employee_id": "E001", "start": "2026-12-04",
                               "unit": "period", "end": "2026-12-08"})
    assert status.startswith("200") and store.get("E001").balance == 2.0
    status, text = _post(app, {"employee_id": "E001", "start": "12/9", "unit": "day"})
    assert status.startswith("400") and "エラー" in text
    assert store.get("E001").balance == 2.0


def test_web_escapes_html():
    svc, store = make()
    store.add(Employee("<b>", "<script>", 1.0))
    status, text = _post(create_app(svc), {"employee_id": "<x>", "start": "2026-12-02"})
    assert "<script>" not in text and "<x>" not in text and "&lt;x&gt;" in text
