"""従業員と申請済みの枠をメモリ内に持つ。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Employee:
    id: str
    name: str
    balance: float
    # 申請済みの枠：(日付, "am" | "pm")
    taken: set = field(default_factory=set, repr=False)


@dataclass(frozen=True)
class LeaveRequest:
    employee_id: str
    start: date
    end: date
    unit: str          # "day" | "am" | "pm" | "period"
    days: float


class Store:
    def __init__(self) -> None:
        self._employees: dict[str, Employee] = {}
        self.requests: list[LeaveRequest] = []

    def add(self, employee: Employee) -> None:
        self._employees[employee.id] = employee

    def get(self, employee_id: str) -> Employee | None:
        return self._employees.get(employee_id)

    def all(self) -> list[Employee]:
        return list(self._employees.values())
