"""状態：従業員、申請済みの占有（日付×午前/午後）、申請記録をメモリ上に持つ。

状態を変えるのは `add`（従業員の登録）と `commit`（検査済みの申請の確定）だけ。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

Slot = Literal["am", "pm"]
Unit = Literal["day", "am", "pm", "period"]


@dataclass
class Employee:
    id: str
    name: str
    balance: float  # 残日数（日）


@dataclass(frozen=True)
class LeaveRecord:
    employee_id: str
    unit: Unit
    start: date
    end: date  # 1日・半日は start と同じ
    days: tuple[date, ...]  # 消費の対象となった営業日
    amount: float  # 消費日数


class Store:
    def __init__(self) -> None:
        self._employees: dict[str, Employee] = {}
        self._slots: dict[str, dict[date, frozenset[Slot]]] = {}
        self._records: dict[str, list[LeaveRecord]] = {}

    def add(self, employee: Employee) -> None:
        if employee.id in self._employees:
            raise ValueError(f"従業員ID {employee.id} はすでに登録されています")
        self._employees[employee.id] = employee
        self._slots[employee.id] = {}
        self._records[employee.id] = []

    def get(self, employee_id: str) -> Employee:
        return self._employees[employee_id]

    def find(self, employee_id: str) -> Employee | None:
        return self._employees.get(employee_id)

    def employees(self) -> list[Employee]:
        return list(self._employees.values())

    def occupied_slots(self, employee_id: str, d: date) -> frozenset[Slot]:
        return self._slots.get(employee_id, {}).get(d, frozenset())

    def records_of(self, employee_id: str) -> list[LeaveRecord]:
        return list(self._records.get(employee_id, []))

    def commit(
        self,
        record: LeaveRecord,
        slots: dict[date, frozenset[Slot]],
        new_balance: float,
    ) -> None:
        """検査済みの申請を確定する。残日数・占有・記録を一度に更新する。"""
        employee = self._employees[record.employee_id]
        occupied = self._slots[record.employee_id]
        for d, s in slots.items():
            occupied[d] = occupied.get(d, frozenset()) | s
        employee.balance = new_balance
        self._records[record.employee_id].append(record)
