"""対象営業日・時間帯への展開と重なり判定。要件 1.1-1.3, 2.1-2.5, 3.1-3.4, 3.6, 3.7。"""
from datetime import date

import pytest

from leave.service import LeaveError, LeaveService
from leave.store import Employee, Store

TODAY = date(2026, 12, 1)


@pytest.fixture
def store():
    s = Store()
    s.add(Employee("E001", "佐藤", 20.0))
    s.add(Employee("E002", "鈴木", 20.0))
    return s


@pytest.fixture
def svc(store):
    return LeaveService(store, today=TODAY)


def snapshot(store, eid="E001"):
    return (store.get(eid).balance, store.records_of(eid))


# --- 1日 ---------------------------------------------------------------
def test_single_day_occupies_both_slots(svc, store):  # 1.1
    rec = svc.apply("E001", date(2026, 12, 2))
    assert rec.unit == "day"
    assert rec.days == (date(2026, 12, 2),)
    assert rec.amount == 1.0
    assert rec.start == rec.end == date(2026, 12, 2)
    assert store.occupied_slots("E001", date(2026, 12, 2)) == {"am", "pm"}
    assert store.records_of("E001") == [rec]


@pytest.mark.parametrize("d", [date(2026, 12, 5), date(2026, 12, 6), date(2027, 1, 11)])
def test_single_day_on_weekend_or_holiday_rejected(svc, store, d):  # 1.2
    before = snapshot(store)
    with pytest.raises(LeaveError, match="土日・祝日"):
        svc.apply("E001", d)
    assert snapshot(store) == before


def test_single_day_overlapping_rejected(svc, store):  # 1.3
    svc.apply("E001", date(2026, 12, 2))
    before = snapshot(store)
    with pytest.raises(LeaveError, match="重なっています"):
        svc.apply("E001", date(2026, 12, 2))
    assert snapshot(store) == before


def test_single_day_on_half_day_applied_day_rejected(svc, store):  # 1.3（人間回答Q6）
    svc.apply("E001", date(2026, 12, 3), unit="am")
    before = snapshot(store)
    with pytest.raises(LeaveError, match="重なっています"):
        svc.apply("E001", date(2026, 12, 3))
    assert snapshot(store) == before


def test_single_day_inside_applied_period_rejected(svc, store):  # 1.3
    svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    with pytest.raises(LeaveError, match="重なっています"):
        svc.apply("E001", date(2026, 12, 8))


# --- 半日 ---------------------------------------------------------------
@pytest.mark.parametrize("unit", ["am", "pm"])
def test_half_day_occupies_one_slot(svc, store, unit):  # 2.1
    rec = svc.apply("E001", date(2026, 12, 3), unit=unit)
    assert rec.unit == unit
    assert rec.amount == 0.5
    assert store.occupied_slots("E001", date(2026, 12, 3)) == {unit}


def test_half_day_on_weekend_or_holiday_rejected(svc, store):  # 2.2
    with pytest.raises(LeaveError, match="土日・祝日"):
        svc.apply("E001", date(2026, 12, 5), unit="am")
    with pytest.raises(LeaveError, match="土日・祝日"):
        svc.apply("E001", date(2027, 1, 1), unit="pm")


@pytest.mark.parametrize("unit", ["am", "pm"])
def test_same_half_twice_rejected(svc, store, unit):  # 2.3
    svc.apply("E001", date(2026, 12, 3), unit=unit)
    before = snapshot(store)
    with pytest.raises(LeaveError, match="重なっています"):
        svc.apply("E001", date(2026, 12, 3), unit=unit)
    assert snapshot(store) == before


def test_half_day_on_full_day_or_period_rejected(svc, store):  # 2.4
    svc.apply("E001", date(2026, 12, 2))
    svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    with pytest.raises(LeaveError, match="重なっています"):
        svc.apply("E001", date(2026, 12, 2), unit="am")
    with pytest.raises(LeaveError, match="重なっています"):
        svc.apply("E001", date(2026, 12, 8), unit="pm")


def test_am_and_pm_same_day_allowed(svc, store):  # 2.5
    svc.apply("E001", date(2026, 12, 3), unit="am")
    svc.apply("E001", date(2026, 12, 3), unit="pm")
    assert store.occupied_slots("E001", date(2026, 12, 3)) == {"am", "pm"}
    with pytest.raises(LeaveError, match="重なっています"):
        svc.apply("E001", date(2026, 12, 3), unit="am")


def test_other_employee_not_affected(svc, store):
    svc.apply("E001", date(2026, 12, 2))
    svc.apply("E002", date(2026, 12, 2))
    assert store.occupied_slots("E002", date(2026, 12, 2)) == {"am", "pm"}


# --- 期間 ---------------------------------------------------------------
def test_period_counts_business_days_only(svc, store):  # 3.1, 3.2
    # 2026-12-04(金)〜12-08(火)：土日を除き 4, 7, 8 の3日
    rec = svc.apply("E001", date(2026, 12, 4), end=date(2026, 12, 8))
    assert rec.unit == "period"
    assert rec.days == (date(2026, 12, 4), date(2026, 12, 7), date(2026, 12, 8))
    assert rec.amount == 3.0
    assert store.occupied_slots("E001", date(2026, 12, 5)) == frozenset()
    assert store.occupied_slots("E001", date(2026, 12, 6)) == frozenset()


def test_period_excludes_holidays(svc, store):  # 3.2
    # 2027-01-08(金)〜01-12(火)：01-11 は成人の日
    rec = svc.apply("E001", date(2027, 1, 8), end=date(2027, 1, 12))
    assert rec.days == (date(2027, 1, 8), date(2027, 1, 12))
    assert rec.amount == 2.0


def test_weekend_inside_period_can_be_applied_later_only_if_business_day(svc, store):  # 3.2
    svc.apply("E001", date(2026, 12, 4), end=date(2026, 12, 8))
    # 期間内の土曜は占有されていないが、土日は申請できない（1.2）
    with pytest.raises(LeaveError, match="土日・祝日"):
        svc.apply("E001", date(2026, 12, 5))


def test_period_with_weekend_ends_accepted(svc, store):  # 3.3
    rec = svc.apply("E001", date(2026, 12, 5), end=date(2026, 12, 13))  # 土〜日
    assert rec.days == tuple(date(2026, 12, d) for d in (7, 8, 9, 10, 11))
    assert rec.start == date(2026, 12, 5) and rec.end == date(2026, 12, 13)


def test_period_without_business_days_rejected(svc, store):  # 3.4
    before = snapshot(store)
    with pytest.raises(LeaveError, match="営業日がありません"):
        svc.apply("E001", date(2026, 12, 5), end=date(2026, 12, 6))
    with pytest.raises(LeaveError, match="営業日がありません"):
        svc.apply("E001", date(2027, 5, 1), end=date(2027, 5, 5))  # 土〜祝
    assert snapshot(store) == before


def test_period_single_day_same_as_day(svc, store):  # 3.6
    rec = svc.apply("E001", date(2026, 12, 2), end=date(2026, 12, 2))
    assert rec.days == (date(2026, 12, 2),)
    assert rec.amount == 1.0
    assert store.occupied_slots("E001", date(2026, 12, 2)) == {"am", "pm"}


def test_period_single_weekend_day_rejected(svc, store):  # 3.4, 3.6
    with pytest.raises(LeaveError):
        svc.apply("E001", date(2026, 12, 5), end=date(2026, 12, 5))


def test_period_partially_overlapping_rejected_entirely(svc, store):  # 3.7
    svc.apply("E001", date(2026, 12, 9), unit="pm")
    before = snapshot(store)
    with pytest.raises(LeaveError, match="重なっています"):
        svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 11))
    assert snapshot(store) == before
    for d in (7, 8, 10, 11):
        assert store.occupied_slots("E001", date(2026, 12, d)) == frozenset()


def test_overlapping_periods_rejected(svc, store):  # 3.7
    svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    with pytest.raises(LeaveError, match="重なっています"):
        svc.apply("E001", date(2026, 12, 9), end=date(2026, 12, 14))


def test_adjacent_periods_allowed(svc, store):
    svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    rec = svc.apply("E001", date(2026, 12, 10), end=date(2026, 12, 11))
    assert rec.amount == 2.0
