"""有給休暇の台帳（付与・申請・承認・取消）。外部ライブラリなし。"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

__all__ = ["Ledger", "LeaveError"]

# 週5日勤務の法定付与日数（労働基準法39条）。添字は付与回数-1。7回目以降は20日。
GRANT_TABLE = (10, 11, 12, 14, 16, 18, 20)
UNITS = {"day": 1.0, "half": 0.5}
CANCELLERS = ("employee", "manager")
PENDING, APPROVED, CANCELLED = "pending", "approved", "cancelled"


class LeaveError(Exception):
    """できない操作。送出したときは状態を変えていない。"""


def add_months(d: date, months: int) -> date:
    """months か月後の応当日。応当日がない月はその月の末日。"""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


@dataclass(frozen=True)
class Grant:
    start: date      # 付与日（この日から使える）
    end: date        # 失効日（この日から使えない）＝付与から2年後
    days: float

    def valid_on(self, d: date) -> bool:
        return self.start <= d < self.end


@dataclass
class Request:
    rid: str
    emp: str
    day: date
    amount: float
    status: str = PENDING


class Ledger:
    def __init__(self) -> None:
        self._hired: dict[str, date] = {}
        self._requests: dict[str, Request] = {}
        self._seq = 0

    # ------------------------------------------------------------ employees
    def add_employee(self, emp_id: str, hired: date) -> None:
        if not isinstance(emp_id, str) or not emp_id:
            raise LeaveError("従業員IDが不正です")
        if not isinstance(hired, date):
            raise LeaveError("入社日が不正です")
        if emp_id in self._hired:
            raise LeaveError(f"従業員 {emp_id} は登録済みです")
        self._hired[emp_id] = hired

    def _hired_of(self, emp_id: str) -> date:
        try:
            return self._hired[emp_id]
        except (KeyError, TypeError):
            raise LeaveError(f"従業員 {emp_id} は未登録です") from None

    def grants(self, emp_id: str, until: date) -> list[Grant]:
        """until までに付与される分（付与日の昇順）。"""
        hired = self._hired_of(emp_id)
        out = []
        k = 0
        while True:
            start = add_months(hired, 6 + 12 * k)
            if start > until:
                return out
            end = add_months(hired, 6 + 12 * (k + 2))
            out.append(Grant(start, end, GRANT_TABLE[min(k, len(GRANT_TABLE) - 1)]))
            k += 1

    # ----------------------------------------------------------- allocation
    def _active(self, emp_id: str) -> list[Request]:
        return [r for r in self._requests.values()
                if r.emp == emp_id and r.status in (PENDING, APPROVED)]

    def _allocate(self, emp_id: str, requests: list[Request], until: date) -> dict[Grant, float] | None:
        """休暇日の早い順に、その日に有効な付与分を失効の近い順に割り当てる。
        割り当てきれなければ None。（点と区間の割当なので、この貪欲法で最適）"""
        horizon = max([until, *(r.day for r in requests)])
        grants = self.grants(emp_id, horizon)
        used = {g: 0.0 for g in grants}
        for r in sorted(requests, key=lambda r: (r.day, r.rid)):
            need = r.amount
            for g in sorted((g for g in grants if g.valid_on(r.day)), key=lambda g: g.end):
                take = min(need, g.days - used[g])
                if take > 0:
                    used[g] += take
                    need -= take
                if need == 0:
                    break
            if need > 0:
                return None
        return used

    # ------------------------------------------------------------- queries
    def balance(self, emp_id: str, on: date) -> float:
        """on 時点で使える残日数（承認待ち・承認済みの申請を引いた値）。"""
        if not isinstance(on, date):
            raise LeaveError("日付が不正です")
        self._hired_of(emp_id)
        used = self._allocate(emp_id, self._active(emp_id), on)
        assert used is not None  # 申請時に割り当て可能なことを確かめている
        total = sum(g.days - u for g, u in used.items() if g.valid_on(on))
        return int(total) if total == int(total) else total

    def status(self, rid: str) -> str:
        return self._get(rid).status

    # ------------------------------------------------------------ commands
    def apply(self, emp_id: str, day: date, unit: str, today: date) -> str:
        self._hired_of(emp_id)
        if unit not in UNITS:
            raise LeaveError(f"unit は day か half です: {unit!r}")
        if not isinstance(day, date) or not isinstance(today, date):
            raise LeaveError("日付が不正です")
        if day <= today:
            raise LeaveError("休暇日の前日までに申請してください")
        amount = UNITS[unit]
        active = self._active(emp_id)
        if sum(r.amount for r in active if r.day == day) + amount > 1:
            raise LeaveError("同じ日の申請は合計1日までです")
        rid = f"R{self._seq + 1:05d}"
        req = Request(rid, emp_id, day, amount)
        if self._allocate(emp_id, [*active, req], day) is None:
            raise LeaveError("残日数が足りません")
        self._seq += 1
        self._requests[rid] = req
        return rid

    def approve(self, rid: str) -> None:
        req = self._get(rid)
        if req.status != PENDING:
            raise LeaveError(f"承認待ちではありません: {req.status}")
        req.status = APPROVED

    def cancel(self, rid: str, by: str, today: date) -> None:
        req = self._get(rid)
        if by not in CANCELLERS:
            raise LeaveError(f"by は employee か manager です: {by!r}")
        if not isinstance(today, date):
            raise LeaveError("日付が不正です")
        if req.status not in (PENDING, APPROVED):
            raise LeaveError(f"取り消せる状態ではありません: {req.status}")
        if by == "employee" and today >= req.day:
            raise LeaveError("本人の取消は休暇日の前日までです")
        req.status = CANCELLED

    def _get(self, rid: str) -> Request:
        try:
            return self._requests[rid]
        except (KeyError, TypeError):
            raise LeaveError(f"申請 {rid} は存在しません") from None
