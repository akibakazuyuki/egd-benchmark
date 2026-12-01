"""5.1 横断シナリオとエラー時の状態不変（要件 3, 4, 7.7, 8）。"""
import copy
from datetime import date, timedelta

import pytest

from leave2.ledger import Ledger, LeaveError

HIRED = date(2024, 4, 1)
PROBE_DAYS = [date(2024, 10, 1), date(2025, 10, 1), date(2026, 9, 30),
              date(2026, 10, 1), date(2026, 12, 1), date(2027, 10, 1)]


def observe(lg, emp="E001"):
    return [lg.balance(emp, on=d) for d in PROBE_DAYS]


def test_3_3_oldest_grant_used_first_so_expiry_loses_less():
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    today = date(2025, 10, 1)  # 10（2024付与）+ 11（2025付与）
    for i in range(3):
        lg.apply("E001", today + timedelta(days=i), unit="day", today=today)
    assert lg.balance("E001", on=today) == 18
    # 古い付与から3日使ったので、2026-10-01 の失効で消えるのは残り7日
    assert lg.balance("E001", on=date(2026, 10, 1)) == 11 + 12


def test_3_1_unused_days_expire_after_two_years():
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    assert lg.balance("E001", on=date(2026, 9, 30)) == 21
    assert lg.balance("E001", on=date(2026, 10, 1)) == 23  # 10 失効、12 付与
    assert lg.balance("E001", on=date(2027, 10, 1)) == 12 + 14


def test_7_7_cancel_returns_to_valid_grant():
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    today = date(2026, 9, 1)
    rid = lg.apply("E001", date(2026, 9, 30), unit="day", today=today)  # 2024付与分を使う
    assert lg.balance("E001", on=today) == 20
    assert lg.balance("E001", on=date(2026, 10, 1)) == 23
    lg.cancel(rid, by="employee", today=date(2026, 9, 30))
    # 戻った1日は 2026-09-30 までは使える
    assert lg.balance("E001", on=date(2026, 9, 30)) == 21
    # 戻り先の付与は 2026-10-01 に失効しているので、それ以降の残日数は増えない
    assert lg.balance("E001", on=date(2026, 10, 1)) == 23


def test_4_2_future_request_allocated_to_not_yet_granted_grant():
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    today = date(2024, 10, 1)
    for i in range(10):
        lg.apply("E001", today + timedelta(days=i), unit="day", today=today)
    lg.apply("E001", date(2025, 11, 1), unit="day", today=today)
    assert lg.balance("E001", on=today) == 0
    assert lg.balance("E001", on=date(2025, 10, 1)) == 10


def test_allocation_reshuffle_keeps_consistency():
    """後から前の日付の申請が入っても、全申請が有効な付与に収まる限り受け付ける。"""
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    today = date(2025, 9, 1)  # 有効：2024付与10日のみ
    # 2025-10-05 の申請（古い付与・新しい付与どちらでも可）を先に9件
    for i in range(9):
        lg.apply("E001", date(2025, 10, 5) + timedelta(days=i), unit="day", today=today)
    # 古い付与しか使えない 2025-09-10 の申請も受け付けられる
    lg.apply("E001", date(2025, 9, 10), unit="day", today=today)
    assert lg.balance("E001", on=today) == 0
    assert lg.balance("E001", on=date(2025, 10, 1)) == 11
    # さらに古い付与しか使えない日の半日も、10/5 以降の分が新しい付与へ回るので受け付ける
    lg.apply("E001", date(2025, 9, 11), unit="half", today=today)
    assert lg.balance("E001", on=today) == 0
    assert lg.balance("E001", on=date(2025, 10, 1)) == 10.5


def test_shortage_on_dates_only_old_grant_covers():
    """古い付与しか使えない日の申請の合計が古い付与を超えると拒否する。"""
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    today = date(2025, 9, 1)
    for i in range(10):
        lg.apply("E001", date(2025, 9, 2) + timedelta(days=i), unit="day", today=today)
    with pytest.raises(LeaveError):
        lg.apply("E001", date(2025, 9, 30), unit="half", today=today)
    lg.apply("E001", date(2025, 10, 1), unit="half", today=today)
    assert lg.balance("E001", on=date(2025, 10, 1)) == 10.5


def test_8_1_every_error_leaves_state_unchanged():
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    lg.add_employee("E002", hired=date(2026, 1, 1))
    today = date(2026, 12, 1)
    pending = lg.apply("E001", date(2026, 12, 10), unit="day", today=today)
    approved = lg.apply("E001", date(2026, 12, 11), unit="half", today=today)
    lg.approve(approved)
    cancelled = lg.apply("E001", date(2026, 12, 12), unit="day", today=today)
    lg.cancel(cancelled, by="employee", today=today)
    for i in range(9):  # 承認済みの半日1件と合わせて年度10件
        lg.apply("E001", date(2026, 12, 20 + i), unit="half", today=today)

    before_state = copy.deepcopy(vars(lg))
    before_obs = observe(lg)

    failing = [
        lambda: lg.add_employee("E001", hired=HIRED),
        lambda: lg.balance("E404", on=today),
        lambda: lg.apply("E404", date(2026, 12, 2), unit="day", today=today),
        lambda: lg.apply("E001", date(2026, 12, 2), unit="hour", today=today),
        lambda: lg.apply("E001", date(2026, 11, 30), unit="day", today=today),
        lambda: lg.apply("E002", date(2025, 12, 31), unit="day", today=date(2025, 12, 1)),
        lambda: lg.apply("E001", date(2026, 12, 10), unit="half", today=today),
        lambda: lg.apply("E001", date(2026, 12, 11), unit="day", today=today),
        lambda: lg.apply("E001", date(2027, 1, 5), unit="half", today=today),  # 半日11回目
        lambda: lg.apply("E002", date(2026, 6, 1), unit="day", today=date(2026, 5, 1)),  # 付与前
        lambda: lg.approve(approved),
        lambda: lg.approve(cancelled),
        lambda: lg.approve("R999"),
        lambda: lg.cancel(approved, by="employee", today=today),
        lambda: lg.cancel(cancelled, by="manager", today=today),
        lambda: lg.cancel(pending, by="manager", today=date(2026, 12, 11)),
        lambda: lg.cancel(pending, by="boss", today=today),
        lambda: lg.cancel("R999", by="manager", today=today),
    ]
    for op in failing:
        with pytest.raises(LeaveError):
            op()
        assert vars(lg) == before_state
        assert observe(lg) == before_obs

    # 残日数不足（大量申請の途中で不足）でも状態不変
    lg2 = Ledger()
    lg2.add_employee("E001", hired=HIRED)
    t = date(2024, 10, 1)
    for i in range(10):
        lg2.apply("E001", t + timedelta(days=i), unit="day", today=t)
    snap = copy.deepcopy(vars(lg2))
    with pytest.raises(LeaveError):
        lg2.apply("E001", t + timedelta(days=30), unit="day", today=t)
    assert vars(lg2) == snap
    # 失敗後に採番がずれていない
    rid = lg2.apply("E001", date(2025, 10, 1), unit="day", today=t)
    assert rid == "R11"


def test_8_2_query_has_no_side_effects():
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    lg.apply("E001", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))
    state = copy.deepcopy(vars(lg))
    first = observe(lg)
    assert observe(lg) == first
    assert vars(lg) == state


def test_multiple_employees_are_independent():
    lg = Ledger()
    lg.add_employee("A", hired=HIRED)
    lg.add_employee("B", hired=date(2020, 4, 1))
    lg.apply("A", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))
    assert lg.balance("A", on=date(2026, 12, 1)) == 22
    # B: 2025-10-01 付与18日 + 2026-10-01 付与20日
    assert lg.balance("B", on=date(2026, 12, 1)) == 38


def test_long_tenure_caps_at_twenty_and_holds_max_forty():
    lg = Ledger()
    lg.add_employee("E001", hired=date(2010, 4, 1))
    assert lg.balance("E001", on=date(2026, 12, 1)) == 40
