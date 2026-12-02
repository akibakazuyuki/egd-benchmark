"""leave2.ledger のユニットテスト：境界値と不変条件のプロパティテスト。"""
import copy
import random
from datetime import date, timedelta

import pytest

from leave2.ledger import Ledger, LeaveError, add_months


# ---------------------------------------------------------------- 境界値

@pytest.mark.parametrize("d, n, expected", [
    (date(2024, 4, 1), 6, date(2024, 10, 1)),
    (date(2024, 8, 31), 6, date(2025, 2, 28)),
    (date(2023, 8, 31), 6, date(2024, 2, 29)),    # うるう年
    (date(2023, 8, 29), 30, date(2026, 2, 28)),   # 2/29 にあたる日がない年
    (date(2024, 12, 31), 6, date(2025, 6, 30)),
    (date(2024, 7, 15), 6, date(2025, 1, 15)),    # 年をまたぐ
])
def test_add_months(d, n, expected):
    assert add_months(d, n) == expected


def test_grant_validity_boundaries():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    g = lg.grants("E", date(2024, 10, 1))[0]
    assert (g.start, g.end, g.days) == (date(2024, 10, 1), date(2026, 10, 1), 10)
    assert lg.balance("E", on=date(2026, 9, 30)) == 21   # 失効日前日はまだ有効
    assert lg.balance("E", on=date(2026, 10, 1)) == 23


def test_balance_before_hire_is_zero():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    assert lg.balance("E", on=date(2000, 1, 1)) == 0


def test_day_can_be_split_across_two_grants():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    today = date(2025, 10, 1)
    for i in range(9):
        lg.apply("E", date(2025, 10, 2) + timedelta(days=i), "day", today=today)
    lg.apply("E", date(2025, 10, 20), "half", today=today)      # 2024年付与分の残り0.5日
    lg.apply("E", date(2025, 10, 21), "day", today=today)       # 0.5 + 2025年付与分0.5
    assert lg.balance("E", on=today) == 10.5
    assert lg.balance("E", on=date(2026, 10, 1)) == 10.5 + 12


def test_leave_after_old_grant_expiry_uses_new_grant():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    today = date(2026, 9, 1)
    for i in range(11):
        lg.apply("E", date(2026, 10, 2) + timedelta(days=i), "day", today=today)
    with pytest.raises(LeaveError):   # 2026-10以降は11日分(2025付与)+12日分(2026付与)=23日まで
        for i in range(11, 30):
            lg.apply("E", date(2026, 10, 2) + timedelta(days=i), "day", today=today)
    assert lg.balance("E", on=date(2026, 10, 1)) == 0
    assert lg.balance("E", on=today) == 21 - 11      # 9月時点では2024付与分10日が残る


def test_status_transitions():
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    rid = lg.apply("E", date(2024, 10, 10), "day", today=date(2024, 10, 1))
    assert lg.status(rid) == "pending"
    lg.approve(rid)
    assert lg.status(rid) == "approved"
    lg.cancel(rid, by="manager", today=date(2024, 10, 1))
    assert lg.status(rid) == "cancelled"


@pytest.mark.parametrize("call", [
    lambda lg: lg.add_employee("", hired=date(2024, 1, 1)),
    lambda lg: lg.add_employee("X", hired="2024-01-01"),
    lambda lg: lg.balance("E", on="2024-10-01"),
    lambda lg: lg.apply("E", "2024-10-10", "day", today=date(2024, 10, 1)),
    lambda lg: lg.apply("E", date(2024, 10, 10), "day", today=None),
    lambda lg: lg.cancel("R00001", by="employee", today=None),
    lambda lg: lg.approve(None),
    lambda lg: lg.balance(None, on=date(2024, 10, 1)),
])
def test_bad_types_raise_leave_error(call):
    lg = Ledger()
    lg.add_employee("E", hired=date(2024, 4, 1))
    lg.apply("E", date(2024, 10, 11), "day", today=date(2024, 10, 1))
    with pytest.raises(LeaveError):
        call(lg)
    assert lg.balance("E", on=date(2024, 10, 1)) == 9


# ------------------------------------------------- 不変条件（プロパティ）

PROBE = [date(2024, 1, 1) + timedelta(days=d) for d in range(0, 365 * 4, 45)]


def _snapshot(lg, emps):
    return ({e: [lg.balance(e, on=d) for d in PROBE] for e in emps},
            {rid: lg.status(rid) for rid in lg._requests})


def _random_op(rng, lg, emps, rids):
    kind = rng.choice(["apply", "apply", "apply", "approve", "cancel", "bad"])
    today = date(2024, 9, 1) + timedelta(days=rng.randrange(0, 700))
    if kind == "apply":
        return lambda: rids.append(lg.apply(rng.choice(emps),
                                            today + timedelta(days=rng.randrange(-3, 60)),
                                            rng.choice(["day", "half"]), today=today))
    if kind == "approve" and rids:
        return lambda: lg.approve(rng.choice(rids))
    if kind == "cancel" and rids:
        return lambda: lg.cancel(rng.choice(rids), by=rng.choice(["employee", "manager"]), today=today)
    return lambda: lg.apply("NOPE", today + timedelta(days=1), "day", today=today)


@pytest.mark.parametrize("seed", range(40))
def test_invariants_random_sequences(seed):
    rng = random.Random(seed)
    lg = Ledger()
    emps = ["A", "B"]
    lg.add_employee("A", hired=date(2023, 3, 31))
    lg.add_employee("B", hired=date(2024, 2, 29))
    rids: list[str] = []
    for _ in range(80):
        before = _snapshot(lg, emps)
        saved = copy.deepcopy(lg)
        op = _random_op(rng, lg, emps, rids)
        try:
            op()
        except LeaveError:
            # 失敗した操作は状態を変えない
            assert _snapshot(lg, emps) == before
            assert lg._seq == saved._seq
            continue
        bal, _ = _snapshot(lg, emps)
        # 残日数は常に0以上
        assert all(b >= 0 for bs in bal.values() for b in bs)
        # 同じ日の有効な申請は合計1日以下
        for e in emps:
            per_day: dict = {}
            for r in lg._active(e):
                per_day[r.day] = per_day.get(r.day, 0) + r.amount
            assert all(v <= 1 for v in per_day.values())


@pytest.mark.parametrize("seed", range(20))
def test_apply_then_cancel_restores_every_balance(seed):
    rng = random.Random(1000 + seed)
    lg = Ledger()
    lg.add_employee("A", hired=date(2022, 5, 31))
    today = date(2024, 11, 1)
    for _ in range(rng.randrange(0, 20)):
        try:
            lg.apply("A", today + timedelta(days=rng.randrange(1, 500)),
                     rng.choice(["day", "half"]), today=today)
        except LeaveError:
            pass
    before, _ = _snapshot(lg, ["A"])
    try:
        rid = lg.apply("A", today + timedelta(days=rng.randrange(1, 500)),
                       rng.choice(["day", "half"]), today=today)
    except LeaveError:
        return
    lg.cancel(rid, by=rng.choice(["employee", "manager"]), today=today)
    assert _snapshot(lg, ["A"])[0] == before


@pytest.mark.parametrize("seed", range(20))
def test_balance_equals_grants_minus_allocated(seed):
    """有効期限内に完全に収まる申請だけなら、残日数＝有効付与の合計−申請日数の合計。"""
    rng = random.Random(2000 + seed)
    lg = Ledger()
    lg.add_employee("A", hired=date(2016, 4, 1))
    today = date(2024, 10, 1)       # 有効：2023付与20日＋2024付与20日（2025-09-30まで両方有効）
    used = 0.0
    for _ in range(rng.randrange(0, 60)):
        d = today + timedelta(days=rng.randrange(1, 364))
        u = rng.choice(["day", "half"])
        try:
            lg.apply("A", d, u, today=today)
            used += 1.0 if u == "day" else 0.5
        except LeaveError:
            pass
    assert lg.balance("A", on=today) == 40 - used
