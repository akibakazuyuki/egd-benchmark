from datetime import date

import pytest

from leave2.ledger import Ledger, LeaveError

D = date


@pytest.fixture
def lg():
    lg = Ledger()
    lg.add_employee("E001", hired=D(2024, 4, 1))
    return lg


# ---- 付与 -------------------------------------------------------------
def test_no_leave_before_six_months(lg):
    assert lg.balance("E001", on=D(2024, 9, 30)) == 0


def test_first_grant_at_six_months(lg):
    assert lg.balance("E001", on=D(2024, 10, 1)) == 10


@pytest.mark.parametrize("years,expected_new", [
    (1, 11), (2, 12), (3, 14), (4, 16), (5, 18), (6, 20), (7, 20), (10, 20),
])
def test_statutory_grant_table(years, expected_new):
    lg = Ledger()
    lg.add_employee("E", hired=D(2000, 4, 1))
    after = lg.balance("E", on=D(2000 + years, 10, 1))
    # 付与日の残 = 前年の付与分 + 今年の付与分（2年前の分は失効）
    prev = [10, 11, 12, 14, 16, 18, 20][min(years - 1, 6)]
    assert after == prev + expected_new


def test_carry_over_and_expiry(lg):
    # 2024-10-01 に10日、2025-10-01 に11日
    assert lg.balance("E001", on=D(2025, 10, 1)) == 21
    assert lg.balance("E001", on=D(2026, 9, 30)) == 21
    # 2026-10-01：2024付与分が失効、12日付与
    assert lg.balance("E001", on=D(2026, 10, 1)) == 23


def test_month_end_hire():
    lg = Ledger()
    lg.add_employee("E", hired=D(2023, 8, 31))
    assert lg.balance("E", on=D(2024, 2, 28)) == 0
    assert lg.balance("E", on=D(2024, 2, 29)) == 10
    lg.add_employee("F", hired=D(2024, 8, 31))
    assert lg.balance("F", on=D(2025, 2, 28)) == 10


# ---- 申請 -------------------------------------------------------------
def test_apply_reduces_balance_while_pending(lg):
    lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22
    lg.apply("E001", D(2026, 12, 3), unit="half", today=D(2026, 12, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 21.5


def test_same_day_apply_allowed_past_rejected(lg):
    lg.apply("E001", D(2026, 12, 1), unit="day", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 11, 30), unit="day", today=D(2026, 12, 1))


def test_invalid_unit_and_unknown_employee(lg):
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="hour", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.apply("E999", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.balance("E999", on=D(2026, 12, 1))


def test_duplicate_employee(lg):
    with pytest.raises(LeaveError):
        lg.add_employee("E001", hired=D(2020, 1, 1))


def test_two_halves_same_day_ok_third_rejected(lg):
    t = D(2026, 12, 1)
    lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="day", today=t)


def test_day_then_half_same_day_rejected(lg):
    t = D(2026, 12, 1)
    lg.apply("E001", D(2026, 12, 2), unit="day", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="day", today=t)


def test_half_and_day_same_day_rejected(lg):
    t = D(2026, 12, 1)
    lg.apply("E001", D(2026, 12, 2), unit="half", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="day", today=t)


def test_insufficient_balance(lg):
    t = D(2026, 12, 1)
    for i in range(23):
        lg.apply("E001", D(2027, 1, 1 + i), unit="day", today=t)
    assert lg.balance("E001", on=t) == 0
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2027, 1, 30), unit="day", today=t)


def test_cannot_borrow_future_grant(lg):
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2024, 9, 30), unit="day", today=D(2024, 9, 1))
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2024, 9, 30), unit="half", today=D(2024, 9, 1))


def test_cannot_use_grant_expired_on_leave_day(lg):
    # 2024付与10日 + 2025付与11日 = 21日。2026-10-01以降は2024分が使えない。
    t = D(2026, 9, 1)
    for i in range(11):
        lg.apply("E001", D(2026, 9, 2 + i), unit="day", today=t)
    # 残り10日は2024付与分だが、9/30までしか使えない
    assert lg.balance("E001", on=t) == 10
    for i in range(10):
        lg.apply("E001", D(2026, 9, 15 + i), unit="day", today=t)
    assert lg.balance("E001", on=t) == 0


def test_oldest_grant_used_first(lg):
    t = D(2026, 9, 1)
    lg.apply("E001", D(2026, 9, 2), unit="day", today=t)
    # 2024付与分から使われたので、失効後の残は2025分11日 + 新規12日
    assert lg.balance("E001", on=D(2026, 10, 1)) == 23


def test_allocation_is_order_independent(lg):
    # 先に遠い日を申請しても、近い日の申請が古い分を使えなくならない
    t = D(2026, 9, 1)
    for i in range(11):
        lg.apply("E001", D(2026, 10, 1 + i), unit="day", today=t)  # 2025分11日
    for i in range(10):
        lg.apply("E001", D(2026, 9, 2 + i), unit="day", today=t)   # 2024分10日
    assert lg.balance("E001", on=t) == 0


def test_half_day_limit_per_leave_year(lg):
    t = D(2025, 10, 1)
    # 年度：2025-10-01 〜 2026-09-30
    for i in range(10):
        lg.apply("E001", D(2025, 10, 2 + i), unit="half", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 9, 30), unit="half", today=t)
    # 1日単位は可
    lg.apply("E001", D(2026, 9, 30), unit="day", today=t)
    # 次の年度は再び10回
    lg.apply("E001", D(2026, 10, 1), unit="half", today=t)


def test_half_day_limit_counts_two_halves_same_day_as_two(lg):
    t = D(2025, 10, 1)
    for d in (2, 2, 3, 3, 4, 4, 5, 5, 6):
        lg.apply("E001", D(2025, 10, d), unit="half", today=t)
    lg.apply("E001", D(2025, 10, 6), unit="half", today=t)  # 10回目は可
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2025, 10, 7), unit="half", today=t)


def test_cancelled_half_does_not_count(lg):
    t = D(2025, 10, 1)
    rids = [lg.apply("E001", D(2025, 10, 2 + i), unit="half", today=t) for i in range(10)]
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2025, 11, 1), unit="half", today=t)
    lg.cancel(rids[0], by="employee", today=t)
    lg.apply("E001", D(2025, 11, 1), unit="half", today=t)


# ---- 承認 -------------------------------------------------------------
def test_approve_once(lg):
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    lg.approve(rid)
    assert lg.status(rid) == "approved"
    with pytest.raises(LeaveError):
        lg.approve(rid)
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


def test_approve_unknown_or_cancelled(lg):
    with pytest.raises(LeaveError):
        lg.approve("nope")
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    lg.cancel(rid, by="employee", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.approve(rid)


# ---- 取消 -------------------------------------------------------------
@pytest.mark.parametrize("by", ["employee", "manager"])
def test_cancel_pending_by_anyone_restores_balance(lg, by):
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    lg.cancel(rid, by=by, today=D(2026, 12, 1))
    assert lg.status(rid) == "cancelled"
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


def test_cancel_approved_only_by_manager(lg):
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    lg.approve(rid)
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today=D(2026, 12, 1))
    assert lg.status(rid) == "approved"
    lg.cancel(rid, by="manager", today=D(2026, 12, 2))  # 当日まで可
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


@pytest.mark.parametrize("approve", [False, True])
def test_nobody_cancels_past_leave(lg, approve):
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    if approve:
        lg.approve(rid)
    for by in ("employee", "manager"):
        with pytest.raises(LeaveError):
            lg.cancel(rid, by=by, today=D(2026, 12, 3))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


def test_cancel_twice_and_bad_by(lg):
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="boss", today=D(2026, 12, 1))
    lg.cancel(rid, by="employee", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.cancel("nope", by="manager", today=D(2026, 12, 1))


def test_cancelled_day_can_be_reapplied(lg):
    t = D(2026, 12, 1)
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=t)
    lg.cancel(rid, by="employee", today=t)
    lg.apply("E001", D(2026, 12, 2), unit="day", today=t)


def test_failed_apply_leaves_state_unchanged(lg):
    t = D(2026, 12, 1)
    lg.apply("E001", D(2026, 12, 2), unit="day", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 2), unit="day", today=t)
    assert lg.balance("E001", on=t) == 22
    rid = lg.apply("E001", D(2026, 12, 3), unit="day", today=t)
    assert rid  # 連番が失敗で進んでも問題ないが、正常に発行されること
