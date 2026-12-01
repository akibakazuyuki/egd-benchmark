from datetime import date

import pytest

from leave.holidays import HOLIDAYS, is_workday, workdays
from leave.service import LeaveError, LeaveService
from leave.store import Employee, Store

TODAY = date(2026, 12, 1)  # 火曜


@pytest.fixture
def store():
    s = Store()
    s.add(Employee("E001", "佐藤", 5.0))
    return s


@pytest.fixture
def svc(store):
    return LeaveService(store, today=TODAY)


def bal(store):
    return store.get("E001").balance


def assert_rejected(svc, store, *args, **kwargs):
    before_bal = bal(store)
    before_reqs = store.requests()
    with pytest.raises(LeaveError):
        svc.apply(*args, **kwargs)
    assert bal(store) == before_bal
    assert store.requests() == before_reqs


# --- 要求の例 ---------------------------------------------------------------

def test_requirement_example(store, svc):
    svc.apply("E001", date(2026, 12, 2))
    svc.apply("E001", date(2026, 12, 3), unit="am")
    svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    assert bal(store) == 5.0 - 1 - 0.5 - 3


# --- 単位 ---------------------------------------------------------------------

def test_single_day(store, svc):
    r = svc.apply("E001", date(2026, 12, 2))
    assert r.days == 1.0 and bal(store) == 4.0


@pytest.mark.parametrize("unit", ["am", "pm"])
def test_half_day(store, svc, unit):
    r = svc.apply("E001", date(2026, 12, 2), unit=unit)
    assert r.days == 0.5 and bal(store) == 4.5


def test_invalid_unit(store, svc):
    assert_rejected(svc, store, "E001", date(2026, 12, 2), unit="evening")


def test_half_day_with_range_rejected(store, svc):
    assert_rejected(svc, store, "E001", date(2026, 12, 2), end=date(2026, 12, 3), unit="am")


def test_end_equal_start_is_single_day(store, svc):
    r = svc.apply("E001", date(2026, 12, 2), end=date(2026, 12, 2))
    assert r.days == 1.0


def test_end_before_start(store, svc):
    assert_rejected(svc, store, "E001", date(2026, 12, 4), end=date(2026, 12, 3))


def test_unknown_employee(svc):
    with pytest.raises(LeaveError):
        svc.apply("E999", date(2026, 12, 2))


# --- 期間の日数（土日・祝日を除く） -------------------------------------------

def test_range_excludes_weekend(store, svc):
    # 12/4(金)〜12/8(火) → 金・月・火 = 3日
    r = svc.apply("E001", date(2026, 12, 4), end=date(2026, 12, 8))
    assert r.days == 3.0 and bal(store) == 2.0


def test_range_excludes_holidays():
    s = Store(); s.add(Employee("E001", "佐藤", 20.0))
    svc = LeaveService(s, today=date(2027, 4, 1))
    # 2027/4/28(水)〜5/7(金)：4/29祝, 5/1-2土日, 5/3-5祝 → 4/28,4/30,5/6,5/7 = 4日
    r = svc.apply("E001", date(2027, 4, 28), end=date(2027, 5, 7))
    assert r.days == 4.0


def test_range_counts_substitute_and_citizens_holiday():
    s = Store(); s.add(Employee("E001", "佐藤", 20.0))
    svc = LeaveService(s, today=date(2026, 9, 1))
    # 2026/9/21(敬老),22(国民の休日),23(秋分) → 9/18(金)〜9/25(金) = 18,24,25 = 3日
    r = svc.apply("E001", date(2026, 9, 18), end=date(2026, 9, 25))
    assert r.days == 3.0


def test_range_only_holidays_rejected(store, svc):
    assert_rejected(svc, store, "E001", date(2026, 12, 5), end=date(2026, 12, 6))


def test_range_across_year_end():
    s = Store(); s.add(Employee("E001", "佐藤", 20.0))
    svc = LeaveService(s, today=TODAY)
    # 12/28(月)〜1/5(火)：12/28-31 = 4, 1/1祝, 1/2-3土日, 1/4,1/5 = 2 → 6日
    r = svc.apply("E001", date(2026, 12, 28), end=date(2027, 1, 5))
    assert r.days == 6.0


# --- 休日の1日・半日 ---------------------------------------------------------

@pytest.mark.parametrize("d", [date(2026, 12, 5), date(2026, 12, 6)])
@pytest.mark.parametrize("unit", ["day", "am", "pm"])
def test_weekend_single_rejected(store, svc, d, unit):
    assert_rejected(svc, store, "E001", d, unit=unit)


@pytest.mark.parametrize("unit", ["day", "am", "pm"])
def test_holiday_single_rejected(store, unit):
    svc = LeaveService(store, today=date(2026, 1, 1))
    assert_rejected(svc, store, "E001", date(2026, 1, 12), unit=unit)  # 成人の日（月）


# --- 残日数 --------------------------------------------------------------------

def test_exact_balance_ok(store, svc):
    svc.apply("E001", date(2026, 12, 2), end=date(2026, 12, 8))  # 水木金月火 = 5
    assert bal(store) == 0.0


def test_insufficient_balance(store, svc):
    assert_rejected(svc, store, "E001", date(2026, 12, 2), end=date(2026, 12, 9))  # 6日


def test_half_balance_allows_half_day_only():
    s = Store(); s.add(Employee("E001", "佐藤", 0.5))
    svc = LeaveService(s, today=TODAY)
    assert_rejected(svc, s, "E001", date(2026, 12, 2))
    svc.apply("E001", date(2026, 12, 2), unit="pm")
    assert s.get("E001").balance == 0.0
    assert_rejected(svc, s, "E001", date(2026, 12, 3), unit="am")


def test_zero_balance():
    s = Store(); s.add(Employee("E001", "佐藤", 0.0))
    svc = LeaveService(s, today=TODAY)
    assert_rejected(svc, s, "E001", date(2026, 12, 2), unit="am")


def test_balance_is_per_employee(store, svc):
    store.add(Employee("E002", "鈴木", 3.0))
    svc.apply("E001", date(2026, 12, 2))
    svc.apply("E002", date(2026, 12, 2))  # 他人と同じ日はよい
    assert bal(store) == 4.0 and store.get("E002").balance == 2.0


# --- 重なり --------------------------------------------------------------------

def test_same_day_twice(store, svc):
    svc.apply("E001", date(2026, 12, 2))
    assert_rejected(svc, store, "E001", date(2026, 12, 2))


def test_am_and_pm_same_day_ok(store, svc):
    svc.apply("E001", date(2026, 12, 2), unit="am")
    svc.apply("E001", date(2026, 12, 2), unit="pm")
    assert bal(store) == 4.0


@pytest.mark.parametrize("unit", ["am", "pm"])
def test_same_half_twice(store, svc, unit):
    svc.apply("E001", date(2026, 12, 2), unit=unit)
    assert_rejected(svc, store, "E001", date(2026, 12, 2), unit=unit)


@pytest.mark.parametrize("unit", ["am", "pm"])
def test_full_day_after_half(store, svc, unit):
    svc.apply("E001", date(2026, 12, 2), unit=unit)
    assert_rejected(svc, store, "E001", date(2026, 12, 2))


@pytest.mark.parametrize("unit", ["am", "pm"])
def test_half_after_full_day(store, svc, unit):
    svc.apply("E001", date(2026, 12, 2))
    assert_rejected(svc, store, "E001", date(2026, 12, 2), unit=unit)


def test_range_overlapping_existing_day(store, svc):
    svc.apply("E001", date(2026, 12, 3), unit="pm")
    assert_rejected(svc, store, "E001", date(2026, 12, 2), end=date(2026, 12, 4))


def test_day_inside_existing_range(store, svc):
    svc.apply("E001", date(2026, 12, 2), end=date(2026, 12, 4))
    assert_rejected(svc, store, "E001", date(2026, 12, 3), unit="am")


def test_ranges_overlapping_at_edge(store, svc):
    svc.apply("E001", date(2026, 12, 2), end=date(2026, 12, 3))
    assert_rejected(svc, store, "E001", date(2026, 12, 3), end=date(2026, 12, 4))


def test_ranges_sharing_only_weekend_ok(store, svc):
    svc.apply("E001", date(2026, 12, 4), end=date(2026, 12, 6))   # 金〜日 = 1日
    svc.apply("E001", date(2026, 12, 5), end=date(2026, 12, 7))   # 土〜月 = 1日
    assert bal(store) == 3.0


def test_adjacent_ranges_ok(store, svc):
    svc.apply("E001", date(2026, 12, 2), end=date(2026, 12, 3))
    svc.apply("E001", date(2026, 12, 4), end=date(2026, 12, 7))
    assert bal(store) == 1.0


# --- 過去日・今日 ----------------------------------------------------------------

def test_today_ok(store, svc):
    svc.apply("E001", TODAY)
    assert bal(store) == 4.0


def test_past_rejected(store, svc):
    assert_rejected(svc, store, "E001", date(2026, 11, 30))


def test_range_starting_in_past_rejected(store, svc):
    assert_rejected(svc, store, "E001", date(2026, 11, 30), end=date(2026, 12, 2))


def test_today_defaults_to_system_date(store):
    svc = LeaveService(store)
    assert svc.today == date.today()


# --- 祝日データの範囲 -----------------------------------------------------------

def test_outside_holiday_data_rejected(store, svc):
    assert_rejected(svc, store, "E001", date(2028, 1, 4))


def test_range_ending_outside_holiday_data_rejected(store, svc):
    assert_rejected(svc, store, "E001", date(2027, 12, 29), end=date(2028, 1, 4))


def test_non_date_rejected(store, svc):
    assert_rejected(svc, store, "E001", "2026-12-02")


# --- 祝日データ ----------------------------------------------------------------

def test_holiday_counts():
    assert sum(d.year == 2026 for d in HOLIDAYS) == 18
    assert sum(d.year == 2027 for d in HOLIDAYS) == 17


def test_no_holiday_on_sunday_without_substitute():
    from datetime import timedelta
    for d in HOLIDAYS:
        if d.weekday() == 6:
            assert d + timedelta(days=1) in HOLIDAYS or d + timedelta(days=3) in HOLIDAYS


def test_workdays_helper():
    assert workdays(date(2026, 12, 4), date(2026, 12, 7)) == [date(2026, 12, 4), date(2026, 12, 7)]
    assert not is_workday(date(2026, 11, 23))
