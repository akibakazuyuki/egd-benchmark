"""有給休暇台帳の公開API（grants・allocation に依存する）。

状態として持つのは従業員の入社日と申請だけで、付与・残日数は都度計算する。
各操作は検証をすべて済ませてから一度だけ状態を変更するため、
LeaveError を送出したときは状態が変わらない。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

from leave2.allocation import Demand, allocate
from leave2.grants import Grant, grant_schedule, period_of

Status = Literal["pending", "approved", "cancelled"]
ACTIVE: frozenset[str] = frozenset({"pending", "approved"})
UNIT_HALVES: dict[str, int] = {"day": 2, "half": 1}
FULL_DAY_HALVES = 2
MAX_HALF_DAYS_PER_PERIOD = 10
CANCELLERS: frozenset[str] = frozenset({"employee", "manager"})


class LeaveError(Exception):
    """業務上できない操作を表す例外。送出時、台帳の状態は変わらない。"""


@dataclass
class LeaveRequest:
    rid: str
    employee_id: str
    day: date
    halves: int
    status: Status
    seq: int

    @property
    def active(self) -> bool:
        return self.status in ACTIVE


class Ledger:
    """有給休暇台帳。"""

    def __init__(self) -> None:
        self._employees: dict[str, date] = {}
        self._requests: dict[str, LeaveRequest] = {}
        self._seq = 0

    # --- 従業員 -----------------------------------------------------------
    def add_employee(self, employee_id: str, hired: date) -> None:
        if employee_id in self._employees:
            raise LeaveError(f"社員ID {employee_id} は登録済みです")
        self._employees[employee_id] = hired

    def _hired(self, employee_id: str) -> date:
        try:
            return self._employees[employee_id]
        except KeyError:
            raise LeaveError(f"社員ID {employee_id} は登録されていません") from None

    # --- 残日数 -----------------------------------------------------------
    def _active_requests(self, employee_id: str) -> list[LeaveRequest]:
        return [r for r in self._requests.values() if r.employee_id == employee_id and r.active]

    @staticmethod
    def _demands(requests: list[LeaveRequest]) -> list[Demand]:
        return [Demand(day=r.day, halves=r.halves, seq=r.seq) for r in requests]

    @staticmethod
    def _grants(hired: date, through: date) -> list[Grant]:
        return grant_schedule(hired, through=through)

    def _feasible(self, hired: date, requests: list[LeaveRequest]) -> bool:
        if not requests:
            return True
        grants = self._grants(hired, max(r.day for r in requests))
        return allocate(grants, self._demands(requests)) is not None

    def balance(self, employee_id: str, on: date) -> float:
        """照会日に使える残日数（承認待ちの申請も差し引いた値）。"""
        hired = self._hired(employee_id)
        requests = self._active_requests(employee_id)
        through = max([on, *(r.day for r in requests)])
        grants = self._grants(hired, through)
        remaining = allocate(grants, self._demands(requests))
        if remaining is None:  # 申請時に保証される不変条件の破れ
            raise AssertionError("有効な申請が付与分に割り当てられません")
        halves = sum(
            remaining[g.index] for g in grants if g.granted_on <= on < g.expires_on
        )
        return halves / 2

    # --- 申請 -------------------------------------------------------------
    def apply(self, employee_id: str, day: date, unit: str, today: date) -> str:
        """休暇を申請し、承認待ちとして記録して申請番号を返す。"""
        hired = self._hired(employee_id)
        if not isinstance(unit, str) or unit not in UNIT_HALVES:
            raise LeaveError(f"単位は 'day' か 'half' で指定してください: {unit!r}")
        halves = UNIT_HALVES[unit]
        if day < today:
            raise LeaveError("過去の日付は申請できません")
        if day < hired:
            raise LeaveError("入社日より前の日付は申請できません")

        active = self._active_requests(employee_id)
        same_day = sum(r.halves for r in active if r.day == day)
        if same_day + halves > FULL_DAY_HALVES:
            raise LeaveError("同じ日の申請の合計が1日を超えます")

        if halves == 1:
            period = period_of(hired, day)
            if period is not None:
                start, end = period
                used = sum(1 for r in active if r.halves == 1 and start <= r.day < end)
                if used >= MAX_HALF_DAYS_PER_PERIOD:
                    raise LeaveError(f"半日休は1年度に{MAX_HALF_DAYS_PER_PERIOD}回までです")

        candidate = LeaveRequest(
            rid=f"R{self._seq + 1}",
            employee_id=employee_id,
            day=day,
            halves=halves,
            status="pending",
            seq=self._seq + 1,
        )
        if not self._feasible(hired, [*active, candidate]):
            raise LeaveError("残日数が不足しています")

        self._seq += 1
        self._requests[candidate.rid] = candidate
        return candidate.rid

    # --- 承認・取消 -------------------------------------------------------
    def _request(self, rid: str) -> LeaveRequest:
        try:
            return self._requests[rid]
        except (KeyError, TypeError):
            raise LeaveError(f"申請 {rid} は存在しません") from None

    def approve(self, rid: str) -> None:
        """承認待ちの申請を承認する。"""
        request = self._request(rid)
        if request.status != "pending":
            raise LeaveError(f"申請 {rid} は承認待ちではありません（{request.status}）")
        request.status = "approved"

    def cancel(self, rid: str, by: str, today: date) -> None:
        """申請を取り消す。by は "employee"（本人）か "manager"（上長）。"""
        if not isinstance(by, str) or by not in CANCELLERS:
            raise LeaveError(f"取消者は 'employee' か 'manager' で指定してください: {by!r}")
        request = self._request(rid)
        if request.status == "cancelled":
            raise LeaveError(f"申請 {rid} は取消済みです")
        if request.day < today:
            raise LeaveError("休暇日を過ぎた申請は取り消せません")
        if by == "employee" and request.status != "pending":
            raise LeaveError("承認済みの申請は本人は取り消せません（上長のみ）")
        request.status = "cancelled"
