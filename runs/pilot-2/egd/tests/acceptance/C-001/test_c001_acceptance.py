"""C-001 受入テスト（具体例 EX-001〜EX-027 に1対1で対応）。

実装前でも各テストが個別に失敗として記録されるよう、import はテスト内で行う。
"""
from datetime import date, timedelta

import pytest

D = date


def _mod():
    from leave2 import ledger
    return ledger


def _ledger(hired=D(2024, 4, 1), emp="E001"):
    m = _mod()
    lg = m.Ledger()
    lg.add_employee(emp, hired=hired)
    return lg, m.LeaveError


def _bal(lg, *days, emp="E001"):
    return [lg.balance(emp, on=d) for d in days]


# ---- 付与

def test_EX_001_no_grant_before_six_months():
    lg, _ = _ledger(D(2026, 4, 1))
    assert lg.balance("E001", on=D(2026, 9, 30)) == 0


def test_EX_002_ten_days_at_six_months():
    lg, _ = _ledger(D(2026, 4, 1))
    assert lg.balance("E001", on=D(2026, 10, 1)) == 10


def test_EX_003_carry_over_with_second_grant():
    lg, _ = _ledger(D(2024, 4, 1))
    assert lg.balance("E001", on=D(2025, 9, 30)) == 10
    assert lg.balance("E001", on=D(2025, 10, 1)) == 21


def test_EX_004_statutory_grant_table():
    lg, _ = _ledger(D(2018, 4, 1))
    assert lg.balance("E001", on=D(2021, 10, 1)) == 12 + 14
    assert lg.balance("E001", on=D(2022, 10, 1)) == 30
    assert lg.balance("E001", on=D(2023, 10, 1)) == 16 + 18
    assert lg.balance("E001", on=D(2024, 10, 1)) == 18 + 20
    assert lg.balance("E001", on=D(2025, 10, 1)) == 40


def test_EX_005_grant_expires_after_two_years():
    lg, _ = _ledger(D(2024, 4, 1))
    assert lg.balance("E001", on=D(2026, 9, 30)) == 21
    assert lg.balance("E001", on=D(2026, 10, 1)) == 23


def test_EX_006_no_corresponding_day_grants_on_first_of_next_month():
    lg, _ = _ledger(D(2024, 8, 31))
    assert lg.balance("E001", on=D(2025, 2, 28)) == 0
    assert lg.balance("E001", on=D(2025, 3, 1)) == 10


def test_EX_007_duplicate_employee_rejected():
    lg, LeaveError = _ledger(D(2024, 4, 1))
    with pytest.raises(LeaveError):
        lg.add_employee("E001", hired=D(2026, 4, 1))
    assert _bal(lg, D(2025, 9, 30), D(2025, 10, 1)) == [10, 21]


# ---- 申請

def test_EX_008_pending_request_reduces_balance():
    lg, _ = _ledger()
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    assert rid is not None
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


def test_EX_009_half_day_and_approval_keeps_balance():
    lg, _ = _ledger()
    rid = lg.apply("E001", D(2026, 12, 2), unit="half", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22.5
    lg.approve(rid)
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22.5


def test_EX_010_insufficient_balance_rejected():
    lg, LeaveError = _ledger(D(2026, 4, 1))
    today = D(2026, 10, 1)
    for i in range(10):
        lg.apply("E001", today + timedelta(days=i), unit="day", today=today)
    assert lg.balance("E001", on=today) == 0
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 10, 20), unit="day", today=today)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 10, 20), unit="half", today=today)
    assert lg.balance("E001", on=today) == 0
    assert lg.balance("E001", on=D(2026, 10, 20)) == 0


def test_EX_011_invalid_unit_or_unknown_employee_rejected():
    lg, LeaveError = _ledger()
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="hour", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.apply("E999", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23
    # 失敗した申請は重複に数えない
    lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


def test_EX_012_past_date_rejected_today_allowed():
    lg, LeaveError = _ledger()
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 11, 30), unit="day", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23
    lg.apply("E001", D(2026, 12, 1), unit="day", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


def test_EX_013_same_day_over_one_day_rejected():
    lg, LeaveError = _ledger()
    t = D(2026, 12, 1)
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="day", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    lg.approve(rid)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    assert lg.balance("E001", on=t) == 22


def test_EX_014_two_halves_same_day_allowed_third_rejected():
    lg, LeaveError = _ledger()
    t = D(2026, 12, 1)
    lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    assert lg.balance("E001", on=t) == 22
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    assert lg.balance("E001", on=t) == 22


def test_EX_015_oldest_grant_used_first():
    lg, _ = _ledger()
    t = D(2026, 9, 1)
    assert lg.balance("E001", on=t) == 21
    lg.apply("E001", D(2026, 9, 10), unit="day", today=t)
    assert lg.balance("E001", on=t) == 20
    assert lg.balance("E001", on=D(2026, 10, 1)) == 23


def test_EX_016_only_grants_valid_on_leave_date_usable():
    lg, LeaveError = _ledger()
    t = D(2026, 9, 1)
    start = D(2026, 10, 5)
    for i in range(23):
        lg.apply("E001", start + timedelta(days=i), unit="day", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", start + timedelta(days=23), unit="day", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", start + timedelta(days=23), unit="half", today=t)
    assert lg.balance("E001", on=start) == 0


def test_EX_017_future_grant_usable_for_future_leave():
    lg, _ = _ledger(D(2026, 4, 1))
    t = D(2026, 9, 1)
    assert lg.balance("E001", on=t) == 0
    lg.apply("E001", D(2026, 10, 5), unit="day", today=t)
    assert lg.balance("E001", on=t) == 0
    assert lg.balance("E001", on=D(2026, 10, 1)) == 9


# ---- 承認

def test_EX_018_approve_invalid_states_rejected():
    lg, LeaveError = _ledger()
    t = D(2026, 12, 1)
    r1 = lg.apply("E001", D(2026, 12, 2), unit="day", today=t)
    lg.approve(r1)
    with pytest.raises(LeaveError):
        lg.approve(r1)
    r2 = lg.apply("E001", D(2026, 12, 3), unit="day", today=t)
    lg.cancel(r2, by="employee", today=t)
    with pytest.raises(LeaveError):
        lg.approve(r2)
    with pytest.raises(LeaveError):
        lg.approve("no-such-request")
    assert lg.balance("E001", on=t) == 22


# ---- 取消

def _with_request(approved):
    lg, LeaveError = _ledger()
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    if approved:
        lg.approve(rid)
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22
    return lg, LeaveError, rid


def test_EX_019_employee_cancels_pending():
    lg, _, rid = _with_request(approved=False)
    lg.cancel(rid, by="employee", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


def test_EX_020_manager_cancels_pending():
    lg, _, rid = _with_request(approved=False)
    lg.cancel(rid, by="manager", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


def test_EX_021_employee_cannot_cancel_approved():
    lg, LeaveError, rid = _with_request(approved=True)
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22
    # 承認済みのまま（再承認はできない）
    with pytest.raises(LeaveError):
        lg.approve(rid)
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


def test_EX_022_manager_cancels_approved_on_leave_day():
    lg, _, rid = _with_request(approved=True)
    lg.cancel(rid, by="manager", today=D(2026, 12, 2))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


def test_EX_023_cancel_invalid_rejected():
    lg, LeaveError, rid = _with_request(approved=False)
    t = D(2026, 12, 1)
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="hr", today=t)
    assert lg.balance("E001", on=t) == 22
    with pytest.raises(LeaveError):
        lg.cancel("no-such-request", by="manager", today=t)
    lg.cancel(rid, by="employee", today=t)
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today=t)
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="manager", today=t)
    assert lg.balance("E001", on=t) == 23


def test_EX_024_reapply_after_cancel():
    lg, _, rid = _with_request(approved=True)
    lg.cancel(rid, by="manager", today=D(2026, 12, 1))
    lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


@pytest.mark.parametrize("approved", [False, True])
def test_EX_025_nobody_cancels_past_leave(approved):
    lg, LeaveError, rid = _with_request(approved=approved)
    for by in ("employee", "manager"):
        with pytest.raises(LeaveError):
            lg.cancel(rid, by=by, today=D(2026, 12, 3))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


# ---- 半日休の回数上限

def _ten_halves():
    lg, LeaveError = _ledger()
    t = D(2026, 12, 1)
    rids = [lg.apply("E001", D(2026, 12, 2) + timedelta(days=i), unit="half", today=t) for i in range(10)]
    lg.approve(rids[0])
    lg.approve(rids[1])
    assert lg.balance("E001", on=t) == 18
    return lg, LeaveError, rids


def test_EX_026_half_day_limit_ten_per_year():
    lg, LeaveError, _ = _ten_halves()
    t = D(2026, 12, 1)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2027, 9, 30), unit="half", today=t)
    assert lg.balance("E001", on=t) == 18
    lg.apply("E001", D(2027, 9, 30), unit="day", today=t)
    assert lg.balance("E001", on=t) == 17


def test_EX_027_half_day_limit_resets_next_year_and_on_cancel():
    lg, LeaveError, rids = _ten_halves()
    t = D(2026, 12, 1)
    lg.apply("E001", D(2027, 10, 1), unit="half", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 20), unit="half", today=t)
    lg.cancel(rids[9], by="employee", today=t)
    lg.apply("E001", D(2026, 12, 20), unit="half", today=t)
    # 2027-10-01 の半日は、その日に有効で失効が近い 2026-10-01 付与分から使う
    assert lg.balance("E001", on=t) == 17.5
