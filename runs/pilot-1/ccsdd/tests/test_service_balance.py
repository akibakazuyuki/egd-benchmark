"""残日数の検査と確定。要件 1.1, 2.1, 3.1, 4.1-4.5, 6.2, 6.4。"""
from datetime import date

import pytest

from leave.service import LeaveError, LeaveService
from leave.store import Employee, Store

TODAY = date(2026, 12, 1)


def setup(balance):
    store = Store()
    store.add(Employee("E001", "佐藤", balance))
    return store, LeaveService(store, today=TODAY)


def state(store):
    return (
        store.get("E001").balance,
        store.records_of("E001"),
        {d: store.occupied_slots("E001", d) for d in (date(2026, 12, n) for n in range(1, 32))},
    )


def test_requirement_document_example():  # 1.1, 2.1, 3.1, 4.4
    store, svc = setup(5.0)
    svc.apply("E001", date(2026, 12, 2))
    assert store.get("E001").balance == 4.0
    svc.apply("E001", date(2026, 12, 3), unit="am")
    assert store.get("E001").balance == 3.5
    svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    assert store.get("E001").balance == 0.5
    assert [r.amount for r in store.records_of("E001")] == [1.0, 0.5, 3.0]


def test_insufficient_balance_rejected_single_day():  # 4.1
    store, svc = setup(0.5)
    before = state(store)
    with pytest.raises(LeaveError, match="残日数が足りません"):
        svc.apply("E001", date(2026, 12, 2))
    assert state(store) == before


def test_insufficient_balance_rejected_half_day():  # 4.1
    store, svc = setup(0.0)
    with pytest.raises(LeaveError, match="残日数が足りません"):
        svc.apply("E001", date(2026, 12, 2), unit="am")
    assert store.get("E001").balance == 0.0


def test_period_exceeding_balance_rejected_entirely():  # 4.2
    store, svc = setup(2.0)
    before = state(store)
    with pytest.raises(LeaveError, match="残日数が足りません"):
        svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))  # 3日
    assert state(store) == before


def test_exact_balance_accepted_to_zero():  # 4.3
    store, svc = setup(3.0)
    svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    assert store.get("E001").balance == 0.0
    with pytest.raises(LeaveError, match="残日数が足りません"):
        svc.apply("E001", date(2026, 12, 10), unit="am")


def test_half_day_exact_balance():  # 4.3
    store, svc = setup(0.5)
    svc.apply("E001", date(2026, 12, 2), unit="pm")
    assert store.get("E001").balance == 0.0


def test_many_half_days_no_rounding_error():  # 4.5
    store, svc = setup(10.0)
    days = [d for d in (date(2026, 12, n) for n in range(1, 32)) if d.weekday() < 5][:10]
    for d in days:
        svc.apply("E001", d, unit="am")
        svc.apply("E001", d, unit="pm")
    assert store.get("E001").balance == 0.0
    with pytest.raises(LeaveError, match="残日数が足りません"):
        svc.apply("E001", date(2026, 12, 21), unit="am")


def test_balance_not_multiple_of_half_is_not_rounded_up():  # 4.1, 4.5
    store, svc = setup(0.4)
    with pytest.raises(LeaveError, match="残日数が足りません"):
        svc.apply("E001", date(2026, 12, 2), unit="am")
    store2, svc2 = setup(1.3)
    svc2.apply("E001", date(2026, 12, 2))
    assert store2.get("E001").balance == pytest.approx(0.3)


def test_rejection_message_shows_need_and_remaining():  # 6.1
    store, svc = setup(2.0)
    with pytest.raises(LeaveError) as ei:
        svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    assert "必要: 3" in str(ei.value) and "残り: 2" in str(ei.value)


def test_accepted_request_recorded():  # 6.4
    store, svc = setup(5.0)
    rec = svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    assert store.records_of("E001") == [rec]
    assert rec.employee_id == "E001"
    assert rec.days == (date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9))
