"""有給休暇の台帳（付与・申請・承認・取消）。

日数は内部では半日単位の整数で持つ（1日 = 2）。

付与のルール（労働基準法39条、週5日勤務、出勤率8割以上とみなす）:
- 最初の付与は入社日の6か月後の応当日。応当日がない月は翌月1日（民法143条）。
- 以後は最初の付与日から1年ごと（応当日がなければ翌月1日）。
- 付与日数は 10, 11, 12, 14, 16, 18, 20（以後20）日。
- 有効期限は付与日から2年（2年後の応当日の前日まで有効）。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

__all__ = ["Ledger", "LeaveError"]

GRANT_DAYS = (10, 11, 12, 14, 16, 18, 20)
UNITS = {"day": 2, "half": 1}  # 半日単位
CANCELLERS = ("employee", "manager")
PENDING, APPROVED, CANCELLED = "pending", "approved", "cancelled"


class LeaveError(Exception):
    """できない操作。送出したとき台帳の状態は変わっていない。"""


def add_months(d: date, months: int) -> date:
    """民法の期間計算での応当日。応当日がない月は翌月1日。"""
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    try:
        return date(y, m, d.day)
    except ValueError:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return date(y, m, 1)


def grant_days(k: int) -> int:
    """k回目（0始まり）の付与日数。"""
    return GRANT_DAYS[min(k, len(GRANT_DAYS) - 1)]


@dataclass
class _Employee:
    hired: date
    first_grant: date
    used: dict = field(default_factory=dict)  # 付与番号 k -> 消化済み（半日単位）

    def grant_date(self, k: int) -> date:
        return add_months(self.first_grant, 12 * k)

    def expiry(self, k: int) -> date:
        """この日から使えない（付与日の2年後の応当日）。"""
        return add_months(self.first_grant, 12 * (k + 2))

    def valid_grants(self, on: date) -> list[int]:
        """on の日に有効な付与の番号（古い順）。"""
        if on < self.first_grant:
            return []
        k = (on.year - self.first_grant.year)
        while k > 0 and self.grant_date(k) > on:
            k -= 1
        while self.grant_date(k + 1) <= on:
            k += 1
        return [j for j in (k - 1, k) if j >= 0 and on < self.expiry(j)]

    def remaining(self, k: int) -> int:
        return 2 * grant_days(k) - self.used.get(k, 0)


@dataclass
class _Request:
    rid: str
    emp: str
    day: date
    halves: int
    status: str
    allocation: list  # [(付与番号, 半日数)]


def _require_date(value, name: str) -> date:
    if not isinstance(value, date):
        raise LeaveError(f"{name} must be a date")
    return value


class Ledger:
    def __init__(self) -> None:
        self._employees: dict[str, _Employee] = {}
        self._requests: dict[str, _Request] = {}
        self._seq = 0

    # ------------------------------------------------------------ employees

    def add_employee(self, emp_id: str, hired: date) -> None:
        if emp_id in self._employees:
            raise LeaveError(f"employee {emp_id} already exists")
        _require_date(hired, "hired")
        self._employees[emp_id] = _Employee(hired=hired, first_grant=add_months(hired, 6))

    def _employee(self, emp_id: str) -> _Employee:
        try:
            return self._employees[emp_id]
        except (KeyError, TypeError):
            raise LeaveError(f"unknown employee {emp_id!r}") from None

    # ------------------------------------------------------------ queries

    def balance(self, emp_id: str, on: date):
        """on の日に使える残日数。承認待ちと承認済みの申請で消化した分を引く。"""
        emp = self._employee(emp_id)
        _require_date(on, "on")
        halves = sum(emp.remaining(k) for k in emp.valid_grants(on))
        return halves // 2 if halves % 2 == 0 else halves / 2

    # ------------------------------------------------------------ operations

    def apply(self, emp_id: str, day: date, unit: str, today: date) -> str:
        emp = self._employee(emp_id)
        _require_date(day, "day")
        _require_date(today, "today")
        if unit not in UNITS:
            raise LeaveError(f"unit must be 'day' or 'half': {unit!r}")
        need = UNITS[unit]
        if day < today:
            raise LeaveError("cannot apply for a past date")
        taken = sum(r.halves for r in self._requests.values()
                    if r.emp == emp_id and r.day == day and r.status != CANCELLED)
        if taken + need > 2:
            raise LeaveError("requests for one day cannot exceed one day")
        # 休暇日に有効で、申請した日までに付与済みの分だけ使う。失効が近い順に消化する。
        allocation = []
        rest = need
        for k in emp.valid_grants(day):
            if emp.grant_date(k) > today or rest == 0:
                continue
            take = min(rest, emp.remaining(k))
            if take > 0:
                allocation.append((k, take))
                rest -= take
        if rest:
            raise LeaveError("insufficient balance")
        for k, n in allocation:
            emp.used[k] = emp.used.get(k, 0) + n
        self._seq += 1
        rid = f"R{self._seq:06d}"
        self._requests[rid] = _Request(rid, emp_id, day, need, PENDING, allocation)
        return rid

    def _request(self, rid: str) -> _Request:
        try:
            return self._requests[rid]
        except (KeyError, TypeError):
            raise LeaveError(f"unknown request {rid!r}") from None

    def approve(self, rid: str) -> None:
        req = self._request(rid)
        if req.status != PENDING:
            raise LeaveError(f"request {rid} is {req.status}, not pending")
        req.status = APPROVED

    def cancel(self, rid: str, by: str, today: date) -> None:
        req = self._request(rid)
        if by not in CANCELLERS:
            raise LeaveError(f"by must be 'employee' or 'manager': {by!r}")
        _require_date(today, "today")
        if req.status == CANCELLED:
            raise LeaveError(f"request {rid} is already cancelled")
        if today > req.day:
            raise LeaveError("cannot cancel after the leave day")
        emp = self._employees[req.emp]
        for k, n in req.allocation:
            emp.used[k] -= n
        req.status = CANCELLED
