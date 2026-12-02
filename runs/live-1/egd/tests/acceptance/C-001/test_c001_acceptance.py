"""C-001 受入テスト。テスト名に具体例ID（EX_nnn）を含める。

実装前は全テストが失敗すること（import はテスト内で行う）。
"""
from datetime import date, timedelta

import pytest


def _mod():
    from leave2 import ledger
    return ledger


def _new(emp="E001", hired=date(2024, 4, 1)):
    m = _mod()
    lg = m.Ledger()
    lg.add_employee(emp, hired=hired)
    return lg, m.LeaveError


# EX-001 入社6か月後に10日付与
def test_EX_001_first_grant_after_six_months():
    lg, _ = _new()
    assert lg.balance("E001", on=date(2024, 9, 30)) == 0
    assert lg.balance("E001", on=date(2024, 10, 1)) == 10


# EX-002 付与日数表（各付与日の残日数＝前回付与分＋今回付与分）
@pytest.mark.parametrize("on, expected", [
    (date(2016, 10, 1), 10),        # 6か月 10
    (date(2017, 10, 1), 10 + 11),   # 1年6か月 11
    (date(2018, 10, 1), 11 + 12),   # 2年6か月 12
    (date(2019, 10, 1), 12 + 14),   # 3年6か月 14
    (date(2020, 10, 1), 14 + 16),   # 4年6か月 16
    (date(2021, 10, 1), 16 + 18),   # 5年6か月 18
    (date(2022, 10, 1), 18 + 20),   # 6年6か月 20
    (date(2023, 10, 1), 20 + 20),   # 7年6か月 20
    (date(2030, 10, 1), 20 + 20),   # 以降も20
])
def test_EX_002_grant_table(on, expected):
    lg, _ = _new(hired=date(2016, 4, 1))
    assert lg.balance("E001", on=on) == expected


# EX-003 繰越と2年での失効
def test_EX_003_carry_over_and_expiry():
    lg, _ = _new()
    assert lg.balance("E001", on=date(2025, 10, 1)) == 21
    assert lg.balance("E001", on=date(2026, 9, 30)) == 21
    assert lg.balance("E001", on=date(2026, 10, 1)) == 23


# EX-004 1日申請と承認（承認待ちも残日数から引く）
def test_EX_004_apply_day_and_approve():
    lg, LeaveError = _new()
    rid = lg.apply("E001", date(2024, 10, 10), unit="day", today=date(2024, 10, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 9
    lg.approve(rid)
    assert lg.balance("E001", on=date(2024, 10, 1)) == 9
    with pytest.raises(LeaveError):   # 承認済みになっているので再承認できない
        lg.approve(rid)


# EX-005 半日申請
def test_EX_005_apply_half():
    lg, _ = _new()
    lg.apply("E001", date(2024, 10, 10), unit="half", today=date(2024, 10, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 9.5


# EX-006 取消で残日数が戻る（承認待ち・承認済み）
def test_EX_006_cancel_pending_restores_balance():
    lg, LeaveError = _new()
    rid = lg.apply("E001", date(2024, 10, 10), unit="day", today=date(2024, 10, 1))
    lg.cancel(rid, by="employee", today=date(2024, 10, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 10
    with pytest.raises(LeaveError):
        lg.approve(rid)


def test_EX_006_cancel_approved_restores_balance():
    lg, LeaveError = _new()
    rid = lg.apply("E001", date(2024, 10, 10), unit="day", today=date(2024, 10, 1))
    lg.approve(rid)
    lg.cancel(rid, by="employee", today=date(2024, 10, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 10
    with pytest.raises(LeaveError):
        lg.approve(rid)


# EX-007 残日数不足
def test_EX_007_no_grant_yet():
    lg, LeaveError = _new(hired=date(2026, 4, 1))
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2026, 9, 10), unit="day", today=date(2026, 9, 1))
    assert lg.balance("E001", on=date(2026, 9, 1)) == 0
    assert lg.balance("E001", on=date(2026, 10, 1)) == 10


def test_EX_007_half_remaining():
    lg, LeaveError = _new()
    today = date(2024, 10, 1)
    for i in range(9):
        lg.apply("E001", date(2024, 10, 2) + timedelta(days=i), unit="day", today=today)
    lg.apply("E001", date(2024, 10, 20), unit="half", today=today)
    assert lg.balance("E001", on=today) == 0.5
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 10, 21), unit="day", today=today)
    assert lg.balance("E001", on=today) == 0.5
    lg.apply("E001", date(2024, 10, 21), unit="half", today=today)
    assert lg.balance("E001", on=today) == 0
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 10, 22), unit="half", today=today)
    assert lg.balance("E001", on=today) == 0


# EX-008 古い付与分から使う
def test_EX_008_oldest_grant_used_first():
    lg, _ = _new()
    today = date(2025, 10, 1)
    assert lg.balance("E001", on=today) == 21
    for d in (6, 7, 8):
        rid = lg.apply("E001", date(2025, 10, d), unit="day", today=today)
        lg.approve(rid)
    assert lg.balance("E001", on=today) == 18
    assert lg.balance("E001", on=date(2026, 9, 30)) == 18
    assert lg.balance("E001", on=date(2026, 10, 1)) == 23


# EX-009 当日・過去日は申請できない（前日まで）
def test_EX_009_same_day_or_past_rejected():
    lg, LeaveError = _new()
    today = date(2024, 10, 1)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 10, 1), unit="day", today=today)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 9, 30), unit="half", today=today)
    assert lg.balance("E001", on=today) == 10
    lg.apply("E001", date(2024, 10, 2), unit="day", today=today)   # 翌日は可
    assert lg.balance("E001", on=today) == 9


# EX-010 同じ日は合計1日まで
def test_EX_010_same_day_total_up_to_one_day():
    lg, LeaveError = _new()
    today = date(2024, 10, 1)
    lg.apply("E001", date(2024, 10, 10), unit="day", today=today)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 10, 10), unit="day", today=today)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 10, 10), unit="half", today=today)
    lg.apply("E001", date(2024, 10, 11), unit="half", today=today)
    lg.apply("E001", date(2024, 10, 11), unit="half", today=today)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 10, 11), unit="half", today=today)
    assert lg.balance("E001", on=today) == 8


def test_EX_010_cancelled_request_frees_the_day():
    lg, _ = _new()
    today = date(2024, 10, 1)
    rid = lg.apply("E001", date(2024, 10, 10), unit="day", today=today)
    lg.cancel(rid, by="employee", today=today)
    lg.apply("E001", date(2024, 10, 10), unit="day", today=today)
    assert lg.balance("E001", on=today) == 9


# EX-011 取消の期限：本人は前日まで、上長は休暇日以降も可
def test_EX_011_employee_cannot_cancel_on_or_after_leave_day():
    lg, LeaveError = _new()
    rid = lg.apply("E001", date(2024, 10, 10), unit="day", today=date(2024, 10, 1))
    lg.approve(rid)
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today=date(2024, 10, 10))
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today=date(2024, 10, 11))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 9


def test_EX_011_employee_can_cancel_day_before():
    lg, _ = _new()
    rid = lg.apply("E001", date(2024, 10, 10), unit="day", today=date(2024, 10, 1))
    lg.approve(rid)
    lg.cancel(rid, by="employee", today=date(2024, 10, 9))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 10


def test_EX_011_manager_can_cancel_after_leave_day():
    lg, _ = _new()
    rid = lg.apply("E001", date(2024, 10, 10), unit="day", today=date(2024, 10, 1))
    lg.approve(rid)
    lg.cancel(rid, by="manager", today=date(2024, 10, 11))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 10


# EX-012 休暇日までに付与される分で申請できる
def test_EX_012_apply_against_future_grant():
    lg, _ = _new(hired=date(2026, 1, 15))
    today = date(2026, 6, 1)
    assert lg.balance("E001", on=today) == 0
    lg.apply("E001", date(2026, 7, 20), unit="day", today=today)
    assert lg.balance("E001", on=date(2026, 7, 15)) == 9


def test_EX_012_future_grant_still_limited():
    lg, LeaveError = _new(hired=date(2026, 1, 15))
    today = date(2026, 6, 1)
    with pytest.raises(LeaveError):   # 付与日より前の休暇日には使えない
        lg.apply("E001", date(2026, 7, 14), unit="day", today=today)
    assert lg.balance("E001", on=date(2026, 7, 15)) == 10


# EX-013 応当日がない月は月末に付与
def test_EX_013_month_end_hire():
    lg, _ = _new(hired=date(2024, 8, 31))
    assert lg.balance("E001", on=date(2025, 2, 27)) == 0
    assert lg.balance("E001", on=date(2025, 2, 28)) == 10


# EX-014 不正な操作はLeaveErrorで状態不変
def test_EX_014_invalid_operations():
    lg, LeaveError = _new()
    today = date(2024, 10, 1)
    rid = lg.apply("E001", date(2024, 10, 10), unit="day", today=today)
    lg.approve(rid)
    done = lg.apply("E001", date(2024, 10, 11), unit="day", today=today)
    lg.cancel(done, by="employee", today=today)
    before = lg.balance("E001", on=today)
    assert before == 9

    bad = [
        lambda: lg.balance("E999", on=today),
        lambda: lg.apply("E999", date(2024, 10, 12), unit="day", today=today),
        lambda: lg.add_employee("E001", hired=date(2020, 1, 1)),
        lambda: lg.apply("E001", date(2024, 10, 12), unit="hour", today=today),
        lambda: lg.cancel(rid, by="hr", today=today),
        lambda: lg.approve("no-such-request"),
        lambda: lg.cancel("no-such-request", by="employee", today=today),
        lambda: lg.approve(rid),
        lambda: lg.cancel(done, by="employee", today=today),
        lambda: lg.cancel(done, by="manager", today=today),
        lambda: lg.approve(done),
    ]
    for op in bad:
        with pytest.raises(LeaveError):
            op()
        assert lg.balance("E001", on=today) == before
    # 二重登録で入社日が変わっていない
    assert lg.balance("E001", on=date(2024, 9, 30)) == 0
    # 不正なbyで取り消されていない
    lg.cancel(rid, by="employee", today=today)
    assert lg.balance("E001", on=today) == 10
