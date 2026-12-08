from datetime import date

import pytest

from leave2.ledger import Ledger, LeaveError


def make(hired=date(2024, 4, 1)):
    lg = Ledger()
    lg.add_employee("E001", hired=hired)
    return lg


# ---- 付与 ----

@pytest.mark.parametrize("on, expected", [
    (date(2024, 9, 30), 0),          # 6か月未満
    (date(2024, 10, 1), 10),         # 6か月で10日
    (date(2025, 9, 30), 10),
    (date(2025, 10, 1), 21),         # 1年6か月で11日（前年分10日は繰越）
    (date(2026, 9, 30), 21),
    (date(2026, 10, 1), 23),         # 最初の10日が失効、11+12
])
def test_grant_and_expiry(on, expected):
    assert make().balance("E001", on=on) == expected


def test_grant_table_caps_at_20():
    lg = make(hired=date(2010, 4, 1))
    # 2025-10-01 は勤続15年6か月: 20日 + 前年20日
    assert lg.balance("E001", on=date(2025, 10, 1)) == 40
    days = [d for _, _, d in lg.grants("E001", until=date(2018, 10, 1))]
    assert days == [10, 11, 12, 14, 16, 18, 20, 20, 20]


def test_month_end_hire():
    lg = make(hired=date(2023, 8, 31))
    assert lg.balance("E001", on=date(2024, 2, 28)) == 0
    assert lg.balance("E001", on=date(2024, 2, 29)) == 10  # 2月末日に付与


# ---- 申請・残日数 ----

def test_example_from_requirement():
    lg = make()
    assert lg.balance("E001", on=date(2026, 12, 1)) == 23
    rid = lg.apply("E001", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))
    assert lg.balance("E001", on=date(2026, 12, 1)) == 22  # 承認待ちも引く
    lg.approve(rid)
    assert lg.balance("E001", on=date(2026, 12, 1)) == 22
    lg.cancel(rid, by="employee", today=date(2026, 12, 1))
    assert lg.balance("E001", on=date(2026, 12, 1)) == 23


def test_half_day():
    lg = make()
    lg.apply("E001", date(2024, 11, 1), unit="half", today=date(2024, 10, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 9.5
    lg.apply("E001", date(2024, 11, 1), unit="half", today=date(2024, 10, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 9
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 11, 1), unit="half", today=date(2024, 10, 1))


def test_same_day_duplicate_rejected():
    lg = make()
    lg.apply("E001", date(2024, 11, 1), unit="day", today=date(2024, 10, 1))
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 11, 1), unit="half", today=date(2024, 10, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 9


def test_cancelled_day_can_be_reapplied():
    lg = make()
    rid = lg.apply("E001", date(2024, 11, 1), unit="day", today=date(2024, 10, 1))
    lg.cancel(rid, by="employee", today=date(2024, 10, 1))
    lg.apply("E001", date(2024, 11, 1), unit="day", today=date(2024, 10, 1))


def test_insufficient_balance():
    lg = make()
    for i in range(10):
        lg.apply("E001", date(2024, 11, 1 + i), unit="day", today=date(2024, 10, 1))
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 11, 20), unit="half", today=date(2024, 10, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 0


def test_before_first_grant_rejected():
    lg = make()
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 9, 30), unit="day", today=date(2024, 9, 1))


def test_future_grant_can_be_used_for_future_date():
    lg = make()
    # 2024-09 時点では未付与だが、休暇日(10/2)には付与済み
    lg.apply("E001", date(2024, 10, 2), unit="day", today=date(2024, 9, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 9


def test_past_date_rejected():
    lg = make()
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 10, 31), unit="day", today=date(2024, 11, 1))


def test_old_grant_used_first():
    lg = make()
    lg.apply("E001", date(2025, 10, 2), unit="day", today=date(2025, 10, 1))
    # 古い10日分から使うので、それが失効した後は 11 + 12 がそのまま残る
    assert lg.balance("E001", on=date(2025, 10, 1)) == 20
    assert lg.balance("E001", on=date(2026, 10, 1)) == 23


def test_cannot_use_expired_grant():
    lg = make()
    # 2026-09-30 までは 10+11 = 21日。最初の10日は 2026-10-01 に失効
    for i in range(11):
        lg.apply("E001", date(2025, 10, 1 + i), unit="day", today=date(2025, 10, 1))
    # 初回10日 + 2025付与分から1日。2026-10-01 時点は 2025付与分の残り10 + 2026付与分12
    assert lg.balance("E001", on=date(2026, 10, 1)) == 22
    assert lg.balance("E001", on=date(2025, 10, 1)) == 10


def test_new_request_must_not_break_existing_ones():
    lg = make()
    # 初回10日をすべて 2026-09 に予約（2026-09-30 で失効する分を使う）
    for i in range(10):
        lg.apply("E001", date(2026, 9, 1 + i), unit="day", today=date(2025, 10, 1))
    # 11日付与分は残っている
    assert lg.balance("E001", on=date(2025, 10, 1)) == 11


# ---- 承認・取消 ----

def test_approve_twice_rejected():
    lg = make()
    rid = lg.apply("E001", date(2024, 11, 1), today=date(2024, 10, 1))
    lg.approve(rid)
    with pytest.raises(LeaveError):
        lg.approve(rid)


def test_approve_cancelled_rejected():
    lg = make()
    rid = lg.apply("E001", date(2024, 11, 1), today=date(2024, 10, 1))
    lg.cancel(rid, by="manager", today=date(2024, 10, 1))
    with pytest.raises(LeaveError):
        lg.approve(rid)


def test_cancel_twice_rejected():
    lg = make()
    rid = lg.apply("E001", date(2024, 11, 1), today=date(2024, 10, 1))
    lg.cancel(rid, by="employee", today=date(2024, 10, 1))
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today=date(2024, 10, 1))


@pytest.mark.parametrize("by", ["employee", "manager"])
def test_cancel_approved_on_or_after_leave_day_rejected(by):
    lg = make()
    rid = lg.apply("E001", date(2024, 11, 1), today=date(2024, 10, 1))
    lg.approve(rid)
    with pytest.raises(LeaveError):
        lg.cancel(rid, by=by, today=date(2024, 11, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 9
    lg.cancel(rid, by=by, today=date(2024, 10, 31))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 10


def test_cancel_invalid_actor():
    lg = make()
    rid = lg.apply("E001", date(2024, 11, 1), today=date(2024, 10, 1))
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="hr", today=date(2024, 10, 1))
    assert lg.status(rid) == "pending"


# ---- 入力エラー ----

def test_unknown_employee_and_request():
    lg = make()
    with pytest.raises(LeaveError):
        lg.balance("E999", on=date(2025, 1, 1))
    with pytest.raises(LeaveError):
        lg.apply("E999", date(2025, 1, 1), today=date(2025, 1, 1))
    with pytest.raises(LeaveError):
        lg.approve("R99999")
    with pytest.raises(LeaveError):
        lg.cancel("R99999", by="employee", today=date(2025, 1, 1))


def test_duplicate_employee():
    lg = make()
    with pytest.raises(LeaveError):
        lg.add_employee("E001", hired=date(2020, 1, 1))


def test_invalid_unit():
    lg = make()
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2024, 11, 1), unit="hour", today=date(2024, 10, 1))


def test_no_limit_on_half_days():
    lg = make()
    for i in range(20):  # 半日20回 = 10日分。回数の上限はない
        lg.apply("E001", date(2024, 11, 1 + i), unit="half", today=date(2024, 10, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 0


def test_grant_usable_until_day_before_two_year_anniversary():
    lg = make()  # 2024-10-01 付与分は 2026-09-30 まで
    lg.apply("E001", date(2026, 9, 30), unit="day", today=date(2026, 9, 1))
    assert lg.balance("E001", on=date(2026, 9, 30)) == 20
