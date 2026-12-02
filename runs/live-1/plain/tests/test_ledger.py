from datetime import date

import pytest

from leave2.ledger import Ledger, LeaveError


def mk(hired=date(2024, 4, 1)):
    lg = Ledger()
    lg.add_employee("E001", hired=hired)
    return lg


def snapshot(lg):
    return {k: (v.status, v.day, v.halves) for k, v in lg._requests.items()}, lg._seq


# ---- 付与 ----
@pytest.mark.parametrize("on,expected", [
    (date(2024, 9, 30), 0),
    (date(2024, 10, 1), 10),          # 6か月
    (date(2025, 9, 30), 10),
    (date(2025, 10, 1), 21),          # 10 + 11
    (date(2026, 9, 30), 21),
    (date(2026, 10, 1), 23),          # 初回10日が失効、11 + 12
    (date(2027, 10, 1), 26),          # 12 + 14
    (date(2028, 10, 1), 30),          # 14 + 16
    (date(2029, 10, 1), 34),          # 16 + 18
    (date(2030, 10, 1), 38),          # 18 + 20
    (date(2031, 10, 1), 40),          # 20 + 20
    (date(2040, 10, 1), 40),
])
def test_grant_schedule(on, expected):
    assert mk().balance("E001", on=on) == expected


def test_month_end_clamp():
    lg = mk(date(2024, 8, 31))
    assert lg.balance("E001", on=date(2025, 2, 27)) == 0
    assert lg.balance("E001", on=date(2025, 2, 28)) == 10
    assert lg.balance("E001", on=date(2027, 2, 27)) == 21
    assert lg.balance("E001", on=date(2027, 2, 28)) == 23


def test_unknown_employee_and_duplicate():
    lg = mk()
    with pytest.raises(LeaveError):
        lg.balance("X", on=date(2025, 1, 1))
    with pytest.raises(LeaveError):
        lg.add_employee("E001", hired=date(2020, 1, 1))


# ---- 申請と残日数 ----
def test_apply_reduces_balance_including_pending():
    lg = mk()
    rid = lg.apply("E001", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))
    assert lg.balance("E001", on=date(2026, 12, 1)) == 22  # 11 + 12 - 1
    lg.approve(rid)
    assert lg.balance("E001", on=date(2026, 12, 1)) == 22
    lg.apply("E001", date(2026, 12, 3), unit="half", today=date(2026, 12, 1))
    assert lg.balance("E001", on=date(2026, 12, 1)) == 21.5


def test_no_advance_borrowing():
    lg = mk()
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 9, 30), unit="day", today=date(2024, 9, 1))
    for d in range(1, 11):
        lg.apply("E001", date(2024, 10, d), unit="day", today=date(2024, 10, 1))
    s = snapshot(lg)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 10, 20), unit="half", today=date(2024, 10, 1))
    assert snapshot(lg) == s
    # 次の付与日以降なら申請できる
    lg.apply("E001", date(2025, 10, 1), unit="day", today=date(2024, 10, 1))


def test_past_date_allowed():
    lg = mk()
    lg.apply("E001", date(2025, 1, 10), unit="day", today=date(2025, 3, 1))
    assert lg.balance("E001", on=date(2025, 3, 1)) == 9


def test_same_day_limit():
    lg = mk()
    d = date(2025, 1, 10)
    lg.apply("E001", d, unit="half", today=d)
    lg.apply("E001", d, unit="half", today=d)
    with pytest.raises(LeaveError):
        lg.apply("E001", d, unit="half", today=d)
    d2 = date(2025, 1, 11)
    lg.apply("E001", d2, unit="day", today=d)
    with pytest.raises(LeaveError):
        lg.apply("E001", d2, unit="half", today=d)
    # 取り消した日はまた申請できる
    rid = lg.apply("E001", date(2025, 1, 12), unit="day", today=d)
    lg.cancel(rid, by="employee", today=d)
    lg.apply("E001", date(2025, 1, 12), unit="day", today=d)


@pytest.mark.parametrize("kwargs", [
    {"unit": "hour"},
])
def test_invalid_unit(kwargs):
    with pytest.raises(LeaveError):
        mk().apply("E001", date(2025, 1, 10), today=date(2025, 1, 1), **kwargs)


def test_before_hire_and_unknown():
    lg = mk()
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 3, 1), unit="day", today=date(2024, 3, 1))
    with pytest.raises(LeaveError):
        lg.apply("E999", date(2025, 3, 1), unit="day", today=date(2025, 3, 1))


# ---- 有効期限・消化順 ----
def test_oldest_grant_used_first_and_expiry():
    lg = mk()
    # 2025/10/1 時点: 初回10日(～2026/9/30) + 11日
    for d in range(1, 4):
        lg.apply("E001", date(2025, 10, d), unit="day", today=date(2025, 10, 1))
    assert lg.balance("E001", on=date(2025, 10, 1)) == 18
    # 初回分の残り7日は 2026/10/1 に失効、2回目の11日は丸々残る
    assert lg.balance("E001", on=date(2026, 10, 1)) == 23


def test_expiring_grant_cannot_be_used_after_expiry():
    lg = mk()
    # 初回10日だけの時期に全部使う予約は不可だが、失効後の日付は新しい分から
    lg.apply("E001", date(2026, 10, 1), unit="day", today=date(2026, 9, 1))
    assert lg.balance("E001", on=date(2026, 10, 1)) == 22
    assert lg.balance("E001", on=date(2026, 9, 30)) == 20  # 10 + 11 - 1（2回目から充当）


def test_earlier_application_cannot_break_later_one():
    lg = mk()
    # 2025/10/1 以降の日付で21日を使い切る
    for d in range(1, 22):
        lg.apply("E001", date(2025, 10, d), unit="day", today=date(2025, 10, 1))
    s = snapshot(lg)
    # 初回分は使い切られているので、それ以前の日付にも申請できない
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2025, 3, 1), unit="day", today=date(2025, 10, 1))
    assert snapshot(lg) == s


# ---- 承認・却下・取消 ----
def test_approve_reject_flow():
    lg = mk()
    r1 = lg.apply("E001", date(2025, 1, 10), unit="day", today=date(2025, 1, 1))
    r2 = lg.apply("E001", date(2025, 1, 11), unit="day", today=date(2025, 1, 1))
    lg.approve(r1)
    lg.reject(r2)
    assert lg.status(r1) == "approved" and lg.status(r2) == "rejected"
    assert lg.balance("E001", on=date(2025, 1, 1)) == 9
    for op in (lambda: lg.approve(r1), lambda: lg.reject(r1),
               lambda: lg.approve(r2), lambda: lg.reject(r2),
               lambda: lg.approve("R999")):
        with pytest.raises(LeaveError):
            op()


def test_employee_can_cancel_only_pending():
    lg = mk()
    r1 = lg.apply("E001", date(2025, 1, 10), unit="day", today=date(2025, 1, 1))
    lg.cancel(r1, by="employee", today=date(2025, 1, 1))
    assert lg.status(r1) == "cancelled"
    assert lg.balance("E001", on=date(2025, 1, 1)) == 10
    r2 = lg.apply("E001", date(2025, 1, 10), unit="day", today=date(2025, 1, 1))
    lg.approve(r2)
    with pytest.raises(LeaveError):
        lg.cancel(r2, by="employee", today=date(2025, 1, 1))
    assert lg.status(r2) == "approved"
    lg.cancel(r2, by="manager", today=date(2025, 2, 1))  # 当日以降でも上長は可
    assert lg.balance("E001", on=date(2025, 2, 1)) == 10


def test_cancel_invalid():
    lg = mk()
    r = lg.apply("E001", date(2025, 1, 10), unit="day", today=date(2025, 1, 1))
    with pytest.raises(LeaveError):
        lg.cancel(r, by="hr", today=date(2025, 1, 1))
    lg.reject(r)
    for by in ("employee", "manager"):
        with pytest.raises(LeaveError):
            lg.cancel(r, by=by, today=date(2025, 1, 1))
    with pytest.raises(LeaveError):
        lg.cancel("R999", by="manager", today=date(2025, 1, 1))


def test_cancel_after_grant_expired_does_not_restore():
    lg = mk()
    r = lg.apply("E001", date(2025, 1, 10), unit="day", today=date(2025, 1, 1))
    lg.approve(r)
    assert lg.balance("E001", on=date(2026, 10, 1)) == 23
    lg.cancel(r, by="manager", today=date(2026, 10, 1))
    assert lg.balance("E001", on=date(2026, 10, 1)) == 23  # 失効済みの初回分には戻らない
    assert lg.balance("E001", on=date(2026, 9, 30)) == 21
