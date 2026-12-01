"""4.2 申請の受付（要件 1.3, 4.2, 5）。"""
from datetime import date, timedelta

import pytest

from leave2.ledger import Ledger, LeaveError

HIRED = date(2024, 4, 1)
TODAY = date(2026, 12, 1)  # 残 23 日（2025付与11 + 2026付与12）


@pytest.fixture
def lg():
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    return lg


def snapshot(lg, emp="E001", on=TODAY):
    return lg.balance(emp, on=on)


def test_5_1_apply_returns_id_and_4_2_deducts_pending(lg):
    rid = lg.apply("E001", date(2026, 12, 2), unit="day", today=TODAY)
    assert isinstance(rid, str) and rid
    assert lg.balance("E001", on=TODAY) == 22


def test_5_1_ids_are_unique(lg):
    a = lg.apply("E001", date(2026, 12, 2), unit="day", today=TODAY)
    b = lg.apply("E001", date(2026, 12, 3), unit="day", today=TODAY)
    assert a != b


def test_5_2_half_counts_as_half(lg):
    lg.apply("E001", date(2026, 12, 2), unit="half", today=TODAY)
    assert lg.balance("E001", on=TODAY) == 22.5


def test_4_2_future_request_deducted_from_earlier_query_date(lg):
    lg.apply("E001", date(2027, 3, 1), unit="day", today=TODAY)
    assert lg.balance("E001", on=TODAY) == 22


@pytest.mark.parametrize("unit", ["DAY", "hour", "", None, "2"])
def test_5_3_invalid_unit_rejected(lg, unit):
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2026, 12, 2), unit=unit, today=TODAY)
    assert snapshot(lg) == 23


def test_1_3_unknown_employee_apply_rejected(lg):
    with pytest.raises(LeaveError):
        lg.apply("E999", date(2026, 12, 2), unit="day", today=TODAY)


def test_5_4_past_day_rejected_same_day_ok(lg):
    with pytest.raises(LeaveError):
        lg.apply("E001", TODAY - timedelta(days=1), unit="day", today=TODAY)
    assert snapshot(lg) == 23
    lg.apply("E001", TODAY, unit="day", today=TODAY)
    assert snapshot(lg) == 22


def test_5_5_before_hire_rejected():
    lg = Ledger()
    lg.add_employee("E002", hired=date(2027, 4, 1))
    with pytest.raises(LeaveError):
        lg.apply("E002", date(2027, 3, 31), unit="day", today=date(2027, 3, 1))


def test_5_6_same_day_half_plus_half_ok(lg):
    lg.apply("E001", date(2026, 12, 2), unit="half", today=TODAY)
    lg.apply("E001", date(2026, 12, 2), unit="half", today=TODAY)
    assert snapshot(lg) == 22
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2026, 12, 2), unit="half", today=TODAY)
    assert snapshot(lg) == 22


def test_5_6_same_day_day_plus_half_rejected(lg):
    lg.apply("E001", date(2026, 12, 2), unit="day", today=TODAY)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2026, 12, 2), unit="half", today=TODAY)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2026, 12, 2), unit="day", today=TODAY)
    assert snapshot(lg) == 22


def test_5_6_half_then_day_rejected(lg):
    lg.apply("E001", date(2026, 12, 2), unit="half", today=TODAY)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2026, 12, 2), unit="day", today=TODAY)


def test_5_7_before_first_grant_rejected():
    lg = Ledger()
    lg.add_employee("E002", hired=HIRED)
    with pytest.raises(LeaveError):
        lg.apply("E002", date(2024, 9, 30), unit="half", today=date(2024, 9, 1))
    # 付与日当日の休暇は、申請日が付与前でも申請できる（休暇日時点で付与済み）
    lg.apply("E002", date(2024, 10, 1), unit="day", today=date(2024, 9, 1))
    assert lg.balance("E002", on=date(2024, 10, 1)) == 9


def test_5_7_exact_use_up_ok_then_rejected():
    lg = Ledger()
    lg.add_employee("E002", hired=HIRED)
    today = date(2024, 10, 1)
    for i in range(10):
        lg.apply("E002", today + timedelta(days=i), unit="day", today=today)
    assert lg.balance("E002", on=today) == 0
    with pytest.raises(LeaveError):
        lg.apply("E002", today + timedelta(days=20), unit="half", today=today)
    assert lg.balance("E002", on=today) == 0


def test_5_7_half_remaining_allows_half_only():
    lg = Ledger()
    lg.add_employee("E002", hired=HIRED)
    today = date(2024, 10, 1)
    for i in range(9):
        lg.apply("E002", today + timedelta(days=i), unit="day", today=today)
    lg.apply("E002", today + timedelta(days=9), unit="half", today=today)
    with pytest.raises(LeaveError):
        lg.apply("E002", today + timedelta(days=10), unit="day", today=today)
    lg.apply("E002", today + timedelta(days=10), unit="half", today=today)
    assert lg.balance("E002", on=today) == 0


def test_5_7_future_grant_usable_only_on_or_after_grant_day():
    lg = Ledger()
    lg.add_employee("E002", hired=HIRED)
    today = date(2024, 10, 1)
    for i in range(10):
        lg.apply("E002", today + timedelta(days=i), unit="day", today=today)
    # 2025-09-30 時点では次の付与（2025-10-01）はまだない
    with pytest.raises(LeaveError):
        lg.apply("E002", date(2025, 9, 30), unit="day", today=today)
    # 2025-10-01 以降の休暇なら次の付与分を使える
    lg.apply("E002", date(2025, 10, 1), unit="day", today=today)
    assert lg.balance("E002", on=today) == 0
    assert lg.balance("E002", on=date(2025, 10, 1)) == 10


def test_5_7_expired_grant_cannot_be_used():
    lg = Ledger()
    lg.add_employee("E002", hired=HIRED)
    # 2026-10-01 時点で有効なのは 2025付与11日 + 2026付与12日 = 23日
    today = date(2026, 10, 1)
    for i in range(23):
        lg.apply("E002", today + timedelta(days=i), unit="day", today=today)
    with pytest.raises(LeaveError):
        lg.apply("E002", today + timedelta(days=30), unit="half", today=today)


def test_5_8_eleventh_half_in_period_rejected_next_period_ok(lg):
    # 年度：2026-10-01 〜 2027-09-30
    for i in range(10):
        lg.apply("E001", date(2026, 12, 2 + i), unit="half", today=TODAY)
    before = snapshot(lg)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2027, 9, 30), unit="half", today=TODAY)
    assert snapshot(lg) == before
    # 1日単位は回数制限の対象外
    lg.apply("E001", date(2027, 9, 30), unit="day", today=TODAY)
    # 次の年度（2027-10-01〜）なら半日を申請できる
    lg.apply("E001", date(2027, 10, 1), unit="half", today=TODAY)


def test_5_8_two_halves_same_day_count_as_two(lg):
    for day in range(2, 7):  # 5日 × 半日2件 = 10件
        lg.apply("E001", date(2026, 12, day), unit="half", today=TODAY)
        lg.apply("E001", date(2026, 12, day), unit="half", today=TODAY)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2026, 12, 7), unit="half", today=TODAY)


def test_5_8_counts_per_employee():
    lg = Ledger()
    lg.add_employee("A", hired=HIRED)
    lg.add_employee("B", hired=HIRED)
    for i in range(10):
        lg.apply("A", date(2026, 12, 2 + i), unit="half", today=TODAY)
    lg.apply("B", date(2026, 12, 2), unit="half", today=TODAY)
    assert lg.balance("A", on=TODAY) == 18
    assert lg.balance("B", on=TODAY) == 22.5


def test_requirement_doc_example(lg):
    rid = lg.apply("E001", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))
    assert lg.balance("E001", on=date(2026, 12, 1)) == 22
