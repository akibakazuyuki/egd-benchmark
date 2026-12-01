"""Store のユニットテスト。要件 4.4, 6.2, 6.3, 6.4。"""
from datetime import date

import pytest

from leave.store import Employee, LeaveRecord, Store


def make_store():
    store = Store()
    store.add(Employee("E001", "佐藤", 5.0))
    store.add(Employee("E002", "鈴木", 2.0))
    return store


def test_add_get_find_and_employees_in_order():
    store = make_store()
    assert store.get("E001").name == "佐藤"
    assert store.get("E001").balance == 5.0
    assert store.find("E002").name == "鈴木"
    assert store.find("E999") is None
    assert [e.id for e in store.employees()] == ["E001", "E002"]


def test_get_unknown_raises_keyerror():
    with pytest.raises(KeyError):
        make_store().get("E999")


def test_duplicate_id_is_rejected():
    store = make_store()
    with pytest.raises(ValueError):
        store.add(Employee("E001", "別人", 1.0))
    assert store.get("E001").name == "佐藤"


def test_initially_nothing_occupied_or_recorded():
    store = make_store()
    assert store.occupied_slots("E001", date(2026, 12, 2)) == frozenset()
    assert store.records_of("E001") == []


def test_commit_updates_balance_slots_and_records_together():
    store = make_store()
    rec1 = LeaveRecord("E001", "am", date(2026, 12, 3), date(2026, 12, 3), (date(2026, 12, 3),), 0.5)
    store.commit(rec1, {date(2026, 12, 3): frozenset({"am"})}, 4.5)
    assert store.get("E001").balance == 4.5
    assert store.occupied_slots("E001", date(2026, 12, 3)) == frozenset({"am"})

    rec2 = LeaveRecord("E001", "pm", date(2026, 12, 3), date(2026, 12, 3), (date(2026, 12, 3),), 0.5)
    store.commit(rec2, {date(2026, 12, 3): frozenset({"pm"})}, 4.0)
    assert store.occupied_slots("E001", date(2026, 12, 3)) == frozenset({"am", "pm"})
    assert store.records_of("E001") == [rec1, rec2]
    # 他の従業員には影響しない
    assert store.occupied_slots("E002", date(2026, 12, 3)) == frozenset()
    assert store.get("E002").balance == 2.0


def test_records_of_returns_copy():
    store = make_store()
    store.records_of("E001").append("x")
    assert store.records_of("E001") == []
