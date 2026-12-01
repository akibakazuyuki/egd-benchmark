"""leave2.ledger のユニットテスト（境界値・内部ルール・不変条件のプロパティテスト）。"""
import random
from datetime import date, datetime, timedelta

import pytest

from leave2.ledger import Ledger, LeaveError, add_months

D = date


# ---------------------------------------------------------------- 応当日の計算

@pytest.mark.parametrize("start, months, expected", [
    (D(2024, 4, 1), 6, D(2024, 10, 1)),
    (D(2024, 8, 31), 6, D(2025, 3, 1)),     # 2/31 はない → 翌月1日
    (D(2023, 8, 29), 6, D(2024, 2, 29)),    # うるう年は 2/29 がある
    (D(2024, 2, 29), 12, D(2025, 3, 1)),    # 平年は 2/29 がない
    (D(2024, 2, 29), 48, D(2028, 2, 29)),
    (D(2024, 7, 31), 5, D(2024, 12, 31)),   # 年をまたがない12月
    (D(2024, 8, 31), 3, D(2024, 12, 1)),    # 11/31 はない
    (D(2024, 6, 30), 6, D(2024, 12, 30)),
    (D(2024, 10, 31), 4, D(2025, 3, 1)),    # 年をまたいで 2/31 はない
])
def test_add_months(start, months, expected):
    assert add_months(start, months) == expected


# ---------------------------------------------------------------- 付与

def _lg(hired=D(2024, 4, 1)):
    lg = Ledger()
    lg.add_employee("E001", hired=hired)
    return lg


def test_grant_table_and_cap_at_twenty():
    lg = _lg(D(2010, 4, 1))
    table = [10, 11, 12, 14, 16, 18, 20, 20, 20]
    for k, days in enumerate(table):
        on = D(2010 + k, 10, 1)
        prev = table[k - 1] if k else 0
        assert lg.balance("E001", on=on) == days + prev


def test_expiry_boundary_day_before_and_on_expiry():
    lg = _lg(D(2024, 4, 1))
    # 2024-10-01 付与の10日は 2026-09-30 まで有効
    assert lg.balance("E001", on=D(2026, 9, 30)) == 10 + 11
    assert lg.balance("E001", on=D(2026, 10, 1)) == 11 + 12


def test_leap_day_grant_expires_end_of_february():
    lg = _lg(D(2023, 8, 29))      # 初回付与 2024-02-29
    assert lg.balance("E001", on=D(2024, 2, 28)) == 0
    assert lg.balance("E001", on=D(2024, 2, 29)) == 10
    # 2回目は 2025-03-01、初回分の失効は 2026-03-01（2026-02-28 まで有効）
    assert lg.balance("E001", on=D(2025, 2, 28)) == 10
    assert lg.balance("E001", on=D(2025, 3, 1)) == 21
    assert lg.balance("E001", on=D(2026, 2, 28)) == 21
    assert lg.balance("E001", on=D(2026, 3, 1)) == 11 + 12


def test_balance_before_hire_is_zero():
    lg = _lg(D(2030, 1, 1))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 0


def test_balance_unknown_employee_raises():
    with pytest.raises(LeaveError):
        _lg().balance("E999", on=D(2026, 12, 1))


@pytest.mark.parametrize("emp, hired", [
    ("", D(2024, 4, 1)), (None, D(2024, 4, 1)), ("E002", "2024-04-01"),
    ("E002", datetime(2024, 4, 1, 9, 0)),
])
def test_add_employee_invalid_input(emp, hired):
    lg = _lg()
    with pytest.raises(LeaveError):
        lg.add_employee(emp, hired=hired)
    with pytest.raises(LeaveError):
        lg.balance("E002", on=D(2026, 12, 1))


# ---------------------------------------------------------------- 申請

def test_request_ids_are_unique_strings():
    lg = _lg()
    t = D(2026, 12, 1)
    ids = [lg.apply("E001", t + timedelta(days=i), unit="day", today=t) for i in range(3)]
    assert len(set(ids)) == 3 and all(isinstance(i, str) for i in ids)


@pytest.mark.parametrize("kwargs", [
    {"day": "2026-12-02", "today": D(2026, 12, 1)},
    {"day": D(2026, 12, 2), "today": None},
    {"day": D(2026, 12, 2), "today": "2026-12-01"},
])
def test_apply_invalid_dates(kwargs):
    lg = _lg()
    with pytest.raises(LeaveError):
        lg.apply("E001", kwargs["day"], unit="day", today=kwargs["today"])
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


def test_one_day_split_across_two_grants():
    # 2024付与10日のうち9.5日を使い、残り0.5日＋2025付与0.5日で1日を充当する
    lg = _lg()
    t = D(2026, 9, 1)
    for i in range(9):
        lg.apply("E001", t + timedelta(days=i), unit="day", today=t)
    lg.apply("E001", D(2026, 9, 10), unit="half", today=t)
    assert lg.balance("E001", on=t) == 11.5
    lg.apply("E001", D(2026, 9, 11), unit="day", today=t)
    assert lg.balance("E001", on=t) == 10.5
    # 2024付与分は使い切り、2025付与分から0.5日。失効後の残りは 10.5 + 12
    assert lg.balance("E001", on=D(2026, 10, 1)) == 22.5


def test_earlier_request_cannot_starve_existing_request():
    # 入社 2026-04-01、2026-10-01付与10日。2027-10-01付与11日、2028-09-30 で初回分失効。
    lg = _lg(D(2026, 4, 1))
    t = D(2026, 10, 1)
    # 初回付与分しか使えない日（2027-09-30 まで）に10日
    for i in range(10):
        lg.apply("E001", D(2027, 9, 1) + timedelta(days=i), unit="day", today=t)
    # さらに前の日は充当先がない（既存の申請を押し出せない）
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 1), unit="day", today=t)
    # 2回目付与後の日なら申請できる
    lg.apply("E001", D(2027, 10, 1), unit="day", today=t)
    assert lg.balance("E001", on=D(2027, 10, 1)) == 10


def test_half_day_limit_counts_per_grant_year_boundary():
    lg = _lg()
    t = D(2026, 12, 1)
    for i in range(9):
        lg.apply("E001", D(2026, 12, 2) + timedelta(days=i), unit="half", today=t)
    lg.apply("E001", D(2027, 9, 30), unit="half", today=t)   # 年度末日は同じ年度
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2027, 9, 29), unit="half", today=t)
    for i in range(10):
        lg.apply("E001", D(2027, 10, 1) + timedelta(days=i), unit="half", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2027, 10, 20), unit="half", today=t)


def test_two_halves_same_day_count_as_two():
    lg = _lg()
    t = D(2026, 12, 1)
    for i in range(5):
        lg.apply("E001", t + timedelta(days=i), unit="half", today=t)
        lg.apply("E001", t + timedelta(days=i), unit="half", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E001", D(2026, 12, 10), unit="half", today=t)


def test_half_day_limit_is_per_employee():
    lg = _lg()
    lg.add_employee("E002", hired=D(2024, 4, 1))
    t = D(2026, 12, 1)
    for i in range(10):
        lg.apply("E001", t + timedelta(days=i), unit="half", today=t)
    lg.apply("E002", t, unit="half", today=t)
    assert lg.balance("E002", on=t) == 22.5


def test_employees_are_independent():
    lg = _lg()
    lg.add_employee("E002", hired=D(2026, 4, 1))
    lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    assert lg.balance("E002", on=D(2026, 12, 1)) == 10
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


# ---------------------------------------------------------------- 取消

def test_cancel_invalid_today_type():
    lg = _lg()
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today="2026-12-01")
    assert lg.balance("E001", on=D(2026, 12, 1)) == 22


def test_employee_can_cancel_pending_on_leave_day():
    lg = _lg()
    rid = lg.apply("E001", D(2026, 12, 2), unit="day", today=D(2026, 12, 1))
    lg.cancel(rid, by="employee", today=D(2026, 12, 2))
    assert lg.balance("E001", on=D(2026, 12, 1)) == 23


def test_unhashable_ids_raise_leave_error():
    lg = _lg()
    with pytest.raises(LeaveError):
        lg.approve(["R1"])
    with pytest.raises(LeaveError):
        lg.cancel({"x": 1}, by="manager", today=D(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.balance(["E001"], on=D(2026, 12, 1))


# ---------------------------------------------------------------- 不変条件（プロパティテスト）

def _snapshot(lg, emps, days):
    bal = {(e, d): lg.balance(e, on=d) for e in emps for d in days}
    st = {rid: r.status for rid, r in lg._requests.items()}
    return bal, st


def _check_invariants(lg, emps, days):
    active = [r for r in lg._requests.values() if r.status != "cancelled"]
    for e in emps:
        # INV-001
        for d in days:
            b = lg.balance(e, on=d)
            assert b >= 0 and (b * 2) == int(b * 2)
        # INV-002
        used = lg._allocate(e, active)
        assert used is not None
        last = max([r.day for r in active if r.emp == e], default=days[-1])
        for g in lg._grants(e, max(last, days[-1])):
            assert used.get(g.index, 0) <= g.halves
        # INV-003
        per_day = {}
        for r in active:
            if r.emp == e:
                per_day[r.day] = per_day.get(r.day, 0) + r.halves
        assert all(v <= 2 for v in per_day.values())
        # INV-005
        per_year = {}
        for r in active:
            if r.emp == e and r.unit == "half":
                y = lg._grant_year(e, r.day)
                per_year[y] = per_year.get(y, 0) + 1
        assert all(v <= 10 for v in per_year.values())


@pytest.mark.parametrize("seed", range(40))
def test_invariants_hold_under_random_operations(seed):
    rng = random.Random(seed)
    lg = Ledger()
    emps = ["E001", "E002"]
    lg.add_employee("E001", hired=D(2023, rng.randint(1, 12), rng.randint(1, 28)))
    # 月末入社（応当日がない月を含む）
    lg.add_employee("E002", hired=D(2025, rng.choice([1, 3, 5, 7, 8, 10, 12]), 31))
    base = D(2026, 1, 1)
    days = [base + timedelta(days=30 * i) for i in range(30)]
    today = base
    rids = ["missing"]
    for _ in range(120):
        today = today + timedelta(days=rng.randint(0, 6))
        before = _snapshot(lg, emps, days)
        op = rng.random()
        try:
            if op < 0.6:
                rid = lg.apply(rng.choice(emps + ["E999"]),
                               today + timedelta(days=rng.randint(-3, 400)),
                               unit=rng.choice(["day", "half", "half", "hour"]), today=today)
                rids.append(rid)
            elif op < 0.8:
                lg.approve(rng.choice(rids))
            else:
                lg.cancel(rng.choice(rids), by=rng.choice(["employee", "manager", "hr"]), today=today)
        except LeaveError:
            # INV-004：失敗した操作の前後で状態が同じ
            assert _snapshot(lg, emps, days) == before
        _check_invariants(lg, emps, days)
