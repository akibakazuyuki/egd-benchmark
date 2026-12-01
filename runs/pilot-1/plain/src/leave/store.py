"""従業員と申請の保存（メモリ上）。"""
from dataclasses import dataclass, field
from datetime import date


@dataclass
class Employee:
    id: str
    name: str
    balance: float


@dataclass(frozen=True)
class LeaveRequest:
    employee_id: str
    start: date
    end: date
    unit: str           # "day" | "am" | "pm"
    days: float         # 消化日数
    dates: tuple        # 対象の稼働日


class Store:
    def __init__(self):
        self._employees: dict[str, Employee] = {}
        self._requests: list[LeaveRequest] = []

    def add(self, employee: Employee) -> None:
        self._employees[employee.id] = employee

    def get(self, employee_id: str) -> Employee | None:
        return self._employees.get(employee_id)

    def employees(self) -> list[Employee]:
        return list(self._employees.values())

    def add_request(self, request: LeaveRequest) -> None:
        self._requests.append(request)

    def requests(self, employee_id: str | None = None) -> list[LeaveRequest]:
        return [r for r in self._requests
                if employee_id is None or r.employee_id == employee_id]
