"""leave2.ledger のユニットテスト・境界値・不変条件のプロパティテスト。"""
import copy
import random
from datetime import date, timedelta

import pytest

from leave2.ledger import Ledger, LeaveError, add_months, grant_days


# ---------------------------------------------------------------- 期間計算

@pytest.mark.parametrize("d, months, expected", [
    (date(2024, 4, 1), 6, date(2024, 10, 1)),
    (date(2024, 8, 31), 6, date(2025, 3, 1)),     # 2/31 がない
    (date(2023, 8, 29), 6, date(2024, 2, 29)),    # うるう年は 2/29 がある
    (date(2023, 8, 30), 6, date(2024, 3, 1)),
    (date(2024, 3, 31), 6, date(2024, 10, 1)),    # 9/31 がない
    (date(2024, 5, 31), 6, date(2024, 12, 1)),    # 11/31 がない
    (date(2024, 6, 30), 6, date(2024, 12, 30)),
    (date(2024, 7, 31), 6, date(2025, 1, 31)),    # 年をまたぐ
    (date(2024, 2, 29), 12, date(2025, 3, 1)),
    (date(2024, 2, 29), 48, date(2028, 2, 29)),
])
def test_add_months(d, months, expected):
    assert add_months(d, months) == expected


def test_grant_days_table():
    assert [grant_days(k) for k in range(9)] == [10, 11, 12, 14, 16, 18, 20, 20, 20]


def test_leap_day_grant_and_expiry():
    lg = Ledger()
    lg.add_employee("E", hired=date(2023, 8, 29))      # 最初の付与 2024-02-29
    assert lg.balance("E", on=date(2024, 2, 28)) == 0
    assert lg.balance("E", on=date(2024, 2, 29)) == 10
    assert lg.balance("E", on=date(2025, 2, 28)) == 10  # 2025-02-29 はない
    assert lg.balance("E", on=date(2025, 3, 1)) == 21
    assert lg.balance("E", on=date(2026, 2, 28)) == 21  # 最初の付与は 2026-03-01 で失効
    assert lg.balance("E", on=date(2026, 3, 1)) == 23


def test_expiry_boundary_day():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    assert lg.balance("E", on=date(2026, 9, 30)) == 21
    assert lg.balance("E", on=date(2026, 10, 1)) == 23
    assert lg.balance("E", on=date(2050, 10, 1)) == 40


def test_balance_before_hire_is_zero():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    assert lg.balance("E", on=date(2000, 1, 1)) == 0


def test_cannot_use_grant_on_its_expiry_date():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    t = date(2026, 9, 1)
    # 2025年付与11日を使い切る（2026-10-01以降の日付は2024年付与を使えない）
    for i in range(11):
        lg.apply("E", date(2026, 10, 1) + timedelta(days=i), unit="day", today=t)
    with pytest.raises(LeaveError):
        lg.apply("E", date(2026, 10, 1) + timedelta(days=11), unit="day", today=t)
    # 失効前日なら2024年付与を使える
    lg.apply("E", date(2026, 9, 30), unit="day", today=t)
    assert lg.balance("E", on=t) == 9


def test_half_split_across_grants():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    t = date(2025, 10, 1)
    for i in range(9):
        lg.apply("E", t + timedelta(days=i), unit="day", today=t)
    lg.apply("E", date(2025, 10, 20), unit="half", today=t)   # 2024年付与は残り0.5日
    lg.apply("E", date(2025, 10, 21), unit="day", today=t)    # 0.5日 + 2025年付与0.5日
    assert lg.balance("E", on=t) == 10.5
    assert lg.balance("E", on=date(2026, 10, 1)) == 22.5


def test_return_types():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    assert isinstance(lg.balance("E", on=date(2026, 12, 1)), int)
    lg.apply("E", date(2026, 12, 2), unit="half", today=date(2026, 12, 1))
    assert lg.balance("E", on=date(2026, 12, 1)) == 22.5


@pytest.mark.parametrize("bad", [None, "2026-12-01", 20261201])
def test_non_date_arguments_rejected(bad):
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    with pytest.raises(LeaveError):
        lg.balance("E", on=bad)
    with pytest.raises(LeaveError):
        lg.apply("E", bad, unit="day", today=date(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.apply("E", date(2026, 12, 2), unit="day", today=bad)
    with pytest.raises(LeaveError):
        lg.add_employee("F", hired=bad)
    rid = lg.apply("E", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.cancel(rid, by="employee", today=bad)
    assert lg.balance("E", on=date(2026, 12, 1)) == 22


def test_unhashable_ids_rejected():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    with pytest.raises(LeaveError):
        lg.balance(["E"], on=date(2026, 12, 1))
    with pytest.raises(LeaveError):
        lg.approve(["R"])


def test_employees_are_independent():
    lg = Ledger()
    lg.add_employee("A", hired=date(2024, 4, 1))
    lg.add_employee("B", hired=date(2024, 4, 1))
    lg.apply("A", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))
    lg.apply("B", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))  # 同じ日でも別人
    assert lg.balance("A", on=date(2026, 12, 1)) == 22
    assert lg.balance("B", on=date(2026, 12, 1)) == 22


def test_request_ids_are_unique():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    t = date(2026, 12, 1)
    ids = [lg.apply("E", t + timedelta(days=i), unit="day", today=t) for i in range(5)]
    assert len(set(ids)) == 5


# ---------------------------------------------------------------- 不変条件

def _state(lg):
    return copy.deepcopy((lg._employees, lg._requests, lg._seq))


def _check_invariants(lg, probe_days):
    for emp_id, emp in lg._employees.items():
        for k, used in emp.used.items():
            assert 0 <= used <= 2 * grant_days(k)            # 付与日数を超えない
        for d in probe_days:
            assert lg.balance(emp_id, on=d) >= 0              # 残日数は0以上
    for req in lg._requests.values():
        emp = lg._employees[req.emp]
        assert sum(n for _, n in req.allocation) == req.halves
        for k, _ in req.allocation:                          # 有効期限内の付与からだけ消化
            assert emp.grant_date(k) <= req.day < emp.expiry(k)
    # 消化済み = 取消されていない申請の割当の合計
    for emp_id, emp in lg._employees.items():
        total = {}
        for req in lg._requests.values():
            if req.emp == emp_id and req.status != "cancelled":
                for k, n in req.allocation:
                    total[k] = total.get(k, 0) + n
        assert {k: v for k, v in emp.used.items() if v} == total
    # 同じ日の申請は合計1日まで
    per_day = {}
    for req in lg._requests.values():
        if req.status != "cancelled":
            key = (req.emp, req.day)
            per_day[key] = per_day.get(key, 0) + req.halves
    assert all(v <= 2 for v in per_day.values())


ALLOWED = {("pending", "approved"), ("pending", "cancelled"), ("approved", "cancelled")}


@pytest.mark.parametrize("seed", range(40))
def test_random_operations_keep_invariants(seed):
    rng = random.Random(seed)
    lg = Ledger()
    emps = ["E1", "E2", "E3"]
    for e in emps:
        lg.add_employee(e, hired=date(2022, 1, 1) + timedelta(days=rng.randrange(0, 900)))
    start = date(2023, 1, 1)
    probe = [start + timedelta(days=30 * i) for i in range(60)]
    today = start
    rids = ["NOPE"]
    for _ in range(300):
        today += timedelta(days=rng.choice([0, 0, 1, 3, 10]))
        op = rng.random()
        before = _state(lg)
        statuses = {r: q.status for r, q in lg._requests.items()}
        try:
            if op < 0.55:
                rids.append(lg.apply(rng.choice(emps + ["X"]),
                                     today + timedelta(days=rng.randrange(-3, 400)),
                                     unit=rng.choice(["day", "half", "half", "bad"]), today=today))
            elif op < 0.75:
                lg.approve(rng.choice(rids))
            elif op < 0.95:
                lg.cancel(rng.choice(rids), by=rng.choice(["employee", "manager", "x"]),
                          today=today + timedelta(days=rng.randrange(-5, 30)))
            else:
                lg.add_employee(rng.choice(emps), hired=today)
        except LeaveError:
            # 失敗した操作は状態を変えない
            after = _state(lg)
            assert repr(after) == repr(before)
        for r, q in lg._requests.items():
            if r in statuses and statuses[r] != q.status:
                assert (statuses[r], q.status) in ALLOWED
        _check_invariants(lg, probe)
