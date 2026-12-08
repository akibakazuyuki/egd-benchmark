"""C-001 受入テスト（有給休暇の付与・申請・承認・取消）。

leave2.ledger は各テストの中で読み込む。実装前は各テストが個別に失敗する。
"""
from datetime import date, timedelta

import pytest


def mod():
    from leave2 import ledger
    return ledger


def new_ledger(hired=date(2024, 4, 1), emp="E001"):
    m = mod()
    lg = m.Ledger()
    lg.add_employee(emp, hired=hired)
    return lg


def raises(fn, *args, **kwargs):
    with pytest.raises(mod().LeaveError):
        fn(*args, **kwargs)


D = date


# ---------------------------------------------------------------- 要求

def test_EX_001_first_grant_after_six_months():
    lg = new_ledger()
    assert lg.balance("E001", on=D(2024, 9, 30)) == 0
    assert lg.balance("E001", on=D(2024, 10, 1)) == 10


def test_EX_002_statutory_grant_table():
    lg = new_ledger(hired=D(2018, 4, 1))
    # 付与日に有効なのは直前の付与と当日の付与（2年前の付与は前日で失効）
    expected = {
        D(2018, 10, 1): 10,       # 10
        D(2019, 10, 1): 10 + 11,
        D(2020, 10, 1): 11 + 12,
        D(2021, 10, 1): 12 + 14,
        D(2022, 10, 1): 14 + 16,
        D(2023, 10, 1): 16 + 18,
        D(2024, 10, 1): 18 + 20,
        D(2025, 10, 1): 20 + 20,
        D(2026, 10, 1): 20 + 20,
    }
    for on, bal in expected.items():
        assert lg.balance("E001", on=on) == bal, on


def test_EX_003_carry_over_and_two_year_expiry():
    lg = new_ledger()
    assert lg.balance("E001", on=D(2025, 9, 30)) == 10
    assert lg.balance("E001", on=D(2025, 10, 1)) == 21
    assert lg.balance("E001", on=D(2026, 9, 30)) == 21
    assert lg.balance("E001", on=D(2026, 10, 1)) == 23


def test_EX_004_full_day_pending_reduces_balance():
    lg = new_ledger()
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    assert rid is not None
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22
    assert lg.balance("E001", on=D(2026, 12, 2)) == 22


def test_EX_005_half_day():
    lg = new_ledger()
    lg.apply("E001", D(2026, 12, 2), unit="half", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22.5


def test_EX_006_approve_keeps_balance():
    lg = new_ledger()
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    lg.approve(rid)
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22
    # 承認済みになっているので、もう一度は承認できない
    raises(lg.approve, rid)
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


@pytest.mark.parametrize("approved", [False, True], ids=["pending", "approved"])
@pytest.mark.parametrize("by", ["employee", "manager"])
def test_EX_007_cancel_restores_balance(approved, by):
    lg = new_ledger()
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    if approved:
        lg.approve(rid)
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22
    lg.cancel(rid, by=by, today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23
    # 取消済みなので承認・再取消はできない
    raises(lg.approve, rid)
    raises(lg.cancel, rid, by=by, today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


# ---------------------------------------------------------------- 回答・提案

def test_EX_008_oldest_grant_is_used_first():
    lg = new_ledger()
    assert lg.balance("E001", on=D(2026, 9, 1)) == 21
    rid = lg.apply("E001", D(2026, 9, 10), unit="day", today=D(2026, 9, 1))
    lg.approve(rid)
    assert lg.balance("E001", on=D(2026, 9, 1)) == 20
    assert lg.balance("E001", on=D(2026, 9, 30)) == 20
    # 2024年付与から消化したので、失効後の残日数は 11 + 12
    assert lg.balance("E001", on=D(2026, 10, 1)) == 23


def test_EX_009_insufficient_balance():
    lg = new_ledger()
    today = D(2024, 10, 1)
    for i in range(9):
        lg.apply("E001", today + timedelta(days=i), unit="day", today=today)
    lg.apply("E001", D(2024, 10, 20), unit="half", today=today)
    assert lg.balance("E001", on=today) == 0.5
    raises(lg.apply, "E001", D(2024, 10, 21), unit="day", today=today)
    assert lg.balance("E001", on=today) == 0.5
    lg.apply("E001", D(2024, 10, 21), unit="half", today=today)
    assert lg.balance("E001", on=today) == 0


def test_EX_010_no_leave_before_first_grant():
    lg = new_ledger()
    raises(lg.apply, "E001", D(2024, 9, 2), unit="day", today=D(2024, 9, 1))
    raises(lg.apply, "E001", D(2024, 9, 2), unit="half", today=D(2024, 9, 1))
    assert lg.balance("E001", on=D(2024, 9, 1)) == 0
    assert lg.balance("E001", on=D(2024, 10, 1)) == 10


def test_EX_011_past_dates_rejected_today_allowed():
    lg = new_ledger()
    raises(lg.apply, "E001", D(2026, 11, 30), unit="day", today=D(2026, 12, 1))
    raises(lg.apply, "E001", D(2026, 11, 30), unit="half", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23
    lg.apply("E001", D(2026, 12, 1), unit="day", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


@pytest.mark.parametrize("approved", [False, True], ids=["pending", "approved"])
def test_EX_012_cancel_only_until_leave_day(approved):
    lg = new_ledger()
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    if approved:
        lg.approve(rid)
    raises(lg.cancel, rid, by="employee", today=D(2026, 12, 3))
    raises(lg.cancel, rid, by="manager", today=D(2026, 12, 3))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22
    # 当日までは取り消せる
    lg.cancel(rid, by="employee", today=D(2026, 12, 2))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


def test_EX_012_manager_can_cancel_on_leave_day():
    lg = new_ledger()
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    lg.approve(rid)
    lg.cancel(rid, by="manager", today=D(2026, 12, 2))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


def test_EX_013_future_grant_cannot_be_used():
    lg = new_ledger()
    today = D(2026, 9, 1)
    for i in range(11):
        lg.apply("E001", D(2026, 10, 5) + timedelta(days=i), unit="day", today=today)
    raises(lg.apply, "E001", D(2026, 10, 16), unit="day", today=today)
    raises(lg.apply, "E001", D(2026, 10, 16), unit="half", today=today)
    # 2025年付与11日を使い切り、2024年付与10日は残る
    assert lg.balance("E001", on=today) == 10
    assert lg.balance("E001", on=D(2026, 10, 1)) == 12
    # 付与後（2026-10-01以降）に申請すれば2026年付与を使える
    lg.apply("E001", D(2026, 10, 16), unit="day", today=D(2026, 10, 1))
    assert lg.balance("E001", on=D(2026, 10, 1)) == 11


def test_EX_014_same_day_total_up_to_one_day():
    lg = new_ledger()
    t = D(2026, 12, 1)
    lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    raises(lg.apply, "E001", D(2026, 12, 2), unit="half", today=t)
    raises(lg.apply, "E001", D(2026, 12, 2), unit="day", today=t)
    assert lg.balance("E001", on=t) == 22


def test_EX_014_full_day_then_half_rejected():
    lg = new_ledger()
    t = D(2026, 12, 1)
    lg.apply("E001", D(2026, 12, 3), unit="day", today=t)
    raises(lg.apply, "E001", D(2026, 12, 3), unit="half", today=t)
    assert lg.balance("E001", on=t) == 22


def test_EX_014_cancelled_request_frees_the_day():
    lg = new_ledger()
    t = D(2026, 12, 1)
    rid = lg.apply("E001", D(2026, 12, 3), unit="day", today=t)
    lg.cancel(rid, by="employee", today=t)
    lg.apply("E001", D(2026, 12, 3), unit="day", today=t)
    assert lg.balance("E001", on=t) == 22


def test_EX_015_invalid_transitions():
    lg = new_ledger()
    t = D(2026, 12, 1)
    approved = lg.apply("E001", D(2026, 12, 2), unit="day", today=t)
    lg.approve(approved)
    cancelled = lg.apply("E001", D(2026, 12, 3), unit="day", today=t)
    lg.cancel(cancelled, by="employee", today=t)
    assert lg.balance("E001", on=t) == 22
    raises(lg.approve, approved)
    raises(lg.approve, cancelled)
    raises(lg.cancel, cancelled, by="manager", today=t)
    raises(lg.approve, "NO-SUCH-ID")
    raises(lg.cancel, "NO-SUCH-ID", by="employee", today=t)
    assert lg.balance("E001", on=t) == 22
    # 失敗のあとも承認済みの申請は取り消せる（状態が壊れていない）
    lg.cancel(approved, by="manager", today=t)
    assert lg.balance("E001", on=t) == 23


def test_EX_016_invalid_inputs():
    lg = new_ledger()
    t = D(2026, 12, 1)
    raises(lg.balance, "E999", on=t)
    raises(lg.apply, "E999", D(2026, 12, 2), unit="day", today=t)
    raises(lg.add_employee, "E001", hired=D(2026, 1, 1))
    assert lg.balance("E001", on=t) == 23  # 元の入社日のまま
    raises(lg.apply, "E001", D(2026, 12, 2), unit="full", today=t)
    raises(lg.apply, "E001", D(2026, 12, 2), unit="hour", today=t)
    assert lg.balance("E001", on=t) == 23
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=t)
    raises(lg.cancel, rid, by="admin", today=t)
    assert lg.balance("E001", on=t) == 22
    lg.approve(rid)  # 承認待ちのまま残っている
    lg.cancel(rid, by="employee", today=t)
    assert lg.balance("E001", on=t) == 23


def test_EX_017_month_end_hire_grant_on_first_of_next_month():
    lg = new_ledger(hired=D(2024, 8, 31))
    assert lg.balance("E001", on=D(2025, 2, 28)) == 0
    assert lg.balance("E001", on=D(2025, 3, 1)) == 10
    assert lg.balance("E001", on=D(2026, 2, 28)) == 10
    assert lg.balance("E001", on=D(2026, 3, 1)) == 21
