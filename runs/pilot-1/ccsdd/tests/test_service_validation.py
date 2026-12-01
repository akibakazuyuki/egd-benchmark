"""LeaveService 入口の検査。要件 2.6, 3.5, 3.8, 5.1, 5.2, 5.3, 6.1, 6.3。"""
from datetime import date, datetime

import pytest

from leave.service import LeaveError, LeaveService
from leave.store import Employee, Store

TODAY = date(2026, 12, 1)  # 火曜日


@pytest.fixture
def store():
    s = Store()
    s.add(Employee("E001", "佐藤", 5.0))
    return s


@pytest.fixture
def svc(store):
    return LeaveService(store, today=TODAY)


def assert_rejected(svc, store, match, *args, **kwargs):
    with pytest.raises(LeaveError, match=match):
        svc.apply(*args, **kwargs)
    assert store.get("E001").balance == 5.0
    assert store.records_of("E001") == []


def test_leave_error_is_exception():
    assert issubclass(LeaveError, Exception)


def test_unknown_employee_rejected(svc, store):  # 6.3
    assert_rejected(svc, store, "従業員が見つかりません", "E999", date(2026, 12, 2))


def test_invalid_unit_rejected(svc, store):  # 2.6
    assert_rejected(svc, store, "単位", "E001", date(2026, 12, 2), unit="evening")
    assert_rejected(svc, store, "単位", "E001", date(2026, 12, 2), unit="period")


def test_period_with_half_day_unit_rejected(svc, store):  # 3.8
    assert_rejected(svc, store, "期間", "E001", date(2026, 12, 7), end=date(2026, 12, 9), unit="am")
    assert_rejected(svc, store, "期間", "E001", date(2026, 12, 7), end=date(2026, 12, 9), unit="pm")


def test_end_before_start_rejected(svc, store):  # 3.5
    assert_rejected(svc, store, "終了日が開始日より前", "E001", date(2026, 12, 9), end=date(2026, 12, 7))


def test_past_date_rejected(svc, store):  # 5.1
    assert_rejected(svc, store, "過去の日付", "E001", date(2026, 11, 30))
    assert_rejected(svc, store, "過去の日付", "E001", date(2026, 11, 30), unit="pm")
    assert_rejected(svc, store, "過去の日付", "E001", date(2026, 11, 30), end=date(2026, 12, 2))


def test_today_is_accepted(svc, store):  # 5.2
    svc.apply("E001", TODAY)  # LeaveError を送出しない


def test_out_of_holiday_data_range_rejected(store):  # 5.3
    svc = LeaveService(store, today=TODAY)
    assert_rejected(svc, store, "範囲外", "E001", date(2028, 1, 4))
    assert_rejected(svc, store, "範囲外", "E001", date(2027, 12, 27), end=date(2028, 1, 5))
    early = LeaveService(store, today=date(2025, 12, 1))
    assert_rejected(early, store, "範囲外", "E001", date(2025, 12, 2))


def test_last_supported_day_accepted(svc, store):  # 5.3 境界
    svc.apply("E001", date(2027, 12, 31))  # 金曜日。LeaveError を送出しない


def test_non_date_values_rejected(svc, store):
    assert_rejected(svc, store, "日付", "E001", "2026-12-02")
    assert_rejected(svc, store, "日付", "E001", datetime(2026, 12, 2, 9, 0))
    assert_rejected(svc, store, "日付", "E001", date(2026, 12, 2), end="2026-12-03")


def test_error_message_is_reason_text(svc):  # 6.1
    with pytest.raises(LeaveError) as ei:
        svc.apply("E001", date(2026, 11, 30))
    assert "過去の日付は申請できません" in str(ei.value)


def test_today_defaults_to_system_date(store):
    svc = LeaveService(store)
    assert svc.today == date.today()
