"""4.3 承認と取消（要件 6, 7）。"""
from datetime import date, timedelta

import pytest

from leave2.ledger import Ledger, LeaveError

HIRED = date(2024, 4, 1)
TODAY = date(2026, 12, 1)
DAY = date(2026, 12, 10)


@pytest.fixture
def lg():
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    return lg


def bal(lg):
    return lg.balance("E001", on=TODAY)


# --- 承認 ----------------------------------------------------------------

def test_6_1_approve_pending_keeps_balance(lg):
    rid = lg.apply("E001", DAY, unit="day", today=TODAY)
    lg.approve(rid)
    assert bal(lg) == 22
    # 承認済みは従業員が取り消せない＝承認済みになったことの観測
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today=TODAY)


def test_6_2_approve_twice_rejected(lg):
    rid = lg.apply("E001", DAY, unit="day", today=TODAY)
    lg.approve(rid)
    with pytest.raises(LeaveError):
        lg.approve(rid)
    assert bal(lg) == 22


def test_6_2_approve_cancelled_rejected(lg):
    rid = lg.apply("E001", DAY, unit="day", today=TODAY)
    lg.cancel(rid, by="employee", today=TODAY)
    with pytest.raises(LeaveError):
        lg.approve(rid)
    assert bal(lg) == 23


def test_6_3_approve_unknown_rejected(lg):
    with pytest.raises(LeaveError):
        lg.approve("R999")


# --- 取消：状態 × 取消者 × 日付 ----------------------------------------------

def make(lg, approved):
    rid = lg.apply("E001", DAY, unit="day", today=TODAY)
    if approved:
        lg.approve(rid)
    return rid


@pytest.mark.parametrize(
    "approved, by, cancel_day, ok",
    [
        # 7.1 従業員×承認待ち：休暇日当日まで可
        (False, "employee", DAY - timedelta(days=1), True),
        (False, "employee", DAY, True),
        (False, "employee", DAY + timedelta(days=1), False),
        # 7.2 従業員×承認済み：不可
        (True, "employee", DAY - timedelta(days=1), False),
        (True, "employee", DAY, False),
        (True, "employee", DAY + timedelta(days=1), False),
        # 7.3 上長×承認待ち・承認済み：休暇日当日まで可
        (False, "manager", DAY - timedelta(days=1), True),
        (False, "manager", DAY, True),
        (False, "manager", DAY + timedelta(days=1), False),
        (True, "manager", DAY - timedelta(days=1), True),
        (True, "manager", DAY, True),
        (True, "manager", DAY + timedelta(days=1), False),
    ],
)
def test_7_cancel_matrix(lg, approved, by, cancel_day, ok):
    rid = make(lg, approved)
    if ok:
        lg.cancel(rid, by=by, today=cancel_day)
        assert bal(lg) == 23  # 7.7 日数が戻る
        with pytest.raises(LeaveError):  # 取消済みになった
            lg.approve(rid)
    else:
        with pytest.raises(LeaveError):
            lg.cancel(rid, by=by, today=cancel_day)
        assert bal(lg) == 22  # 8.1 状態不変
        if not approved:
            lg.approve(rid)  # まだ承認待ちのまま


@pytest.mark.parametrize("by", ["employee", "manager"])
def test_7_5_cancel_twice_rejected(lg, by):
    rid = make(lg, approved=False)
    lg.cancel(rid, by="manager", today=TODAY)
    with pytest.raises(LeaveError):
        lg.cancel(rid, by=by, today=TODAY)
    assert bal(lg) == 23


def test_7_6_unknown_rid_rejected(lg):
    with pytest.raises(LeaveError):
        lg.cancel("R999", by="manager", today=TODAY)


@pytest.mark.parametrize("by", ["hr", "Employee", "", None])
def test_7_6_invalid_by_rejected(lg, by):
    rid = make(lg, approved=False)
    with pytest.raises(LeaveError):
        lg.cancel(rid, by=by, today=TODAY)
    assert bal(lg) == 22
    lg.approve(rid)


def test_7_8_cancelled_half_not_counted(lg):
    rids = [lg.apply("E001", date(2026, 12, 2 + i), unit="half", today=TODAY) for i in range(10)]
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2026, 12, 20), unit="half", today=TODAY)
    lg.cancel(rids[0], by="employee", today=TODAY)
    lg.apply("E001", date(2026, 12, 20), unit="half", today=TODAY)


def test_cancel_frees_same_day_slot(lg):
    rid = lg.apply("E001", DAY, unit="day", today=TODAY)
    lg.cancel(rid, by="employee", today=TODAY)
    lg.apply("E001", DAY, unit="day", today=TODAY)
    assert bal(lg) == 22


def test_requirement_doc_example():
    lg = Ledger()
    lg.add_employee("E001", hired=date(2024, 4, 1))
    rid = lg.apply("E001", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))
    lg.approve(rid)
    with pytest.raises(LeaveError):  # 承認後は本人は取り消せない
        lg.cancel(rid, by="employee", today=date(2026, 12, 1))
    lg.cancel(rid, by="manager", today=date(2026, 12, 1))
    assert lg.balance("E001", on=date(2026, 12, 1)) == 23
