"""有給休暇の付与・申請・承認・取消を管理する台帳。

主な規則（社内ルールは人事確認済み）:

- 付与: 入社日の6か月後に10日、以後1年ごとに 11, 12, 14, 16, 18, 20日
  （労働基準法39条、週5日勤務・出勤率8割以上を前提）。
  応当日がない月（例: 8/31入社 → 2月）は月末日とする。
- 有効期限: 付与日から2年（2年後の応当日の前日まで使える）。期限内の未使用分は
  次年度へ繰り越され、期限が来たら消える。
- 消化順: 期限の早い付与分（古い分）から使う。
- 申請単位: "day"（1日）か "half"（半日）。同じ日に申請できるのは合計1日まで
  （半日なら2件まで）。
- 申請できる日: 申請日（today）以降。残日数は休暇日時点で有効な付与分で判定する。
- 取消: 承認待ちは本人・上長ともいつでも取り消せる（上長の取消は却下を兼ねる）。
  承認済みは休暇日の前日まで、本人・上長とも取り消せる。取り消した分は残日数に戻る。
- 残日数: 指定日に有効な付与分の未使用日数。承認待ち・承認済みの申請を引いた値。
"""

from __future__ import annotations

import calendar
import itertools
from dataclasses import dataclass
from datetime import date

__all__ = ["Ledger", "LeaveError"]

# 勤続年数ごとの付与日数（index 0 = 入社6か月後、1 = 1年6か月後, ...）
GRANT_TABLE = (10, 11, 12, 14, 16, 18, 20)
VALID_YEARS = 2

UNITS = {"day": 2, "half": 1}  # 内部では半日単位の整数で数える
ACTORS = ("employee", "manager")

PENDING = "pending"
APPROVED = "approved"
CANCELLED = "cancelled"


class LeaveError(Exception):
    """台帳に対してできない操作をしたときに送出する。"""


def _add_months(d: date, months: int) -> date:
    total = d.year * 12 + (d.month - 1) + months
    year, month0 = divmod(total, 12)
    month = month0 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


@dataclass(frozen=True)
class _Grant:
    granted: date
    expires: date  # この日以降は使えない
    halves: int

    def valid_on(self, d: date) -> bool:
        return self.granted <= d < self.expires


@dataclass
class _Request:
    rid: str
    employee: str
    leave_date: date
    unit: str
    halves: int
    status: str = PENDING


class Ledger:
    def __init__(self) -> None:
        self._hired: dict[str, date] = {}
        self._requests: dict[str, _Request] = {}

    # ---- 従業員 ----

    def add_employee(self, employee_id: str, hired: date) -> None:
        if not isinstance(employee_id, str) or not employee_id:
            raise LeaveError("従業員IDが不正です")
        if not isinstance(hired, date):
            raise LeaveError("入社日が不正です")
        if employee_id in self._hired:
            raise LeaveError(f"従業員 {employee_id} は登録済みです")
        self._hired[employee_id] = hired

    def _require_employee(self, employee_id: str) -> date:
        try:
            return self._hired[employee_id]
        except (KeyError, TypeError):
            raise LeaveError(f"従業員 {employee_id} は登録されていません") from None

    # ---- 付与 ----

    def grants(self, employee_id: str, until: date) -> list[tuple[date, date, float]]:
        """until までに付与された分を (付与日, 失効日, 日数) で返す（参照用）。"""
        self._require_employee(employee_id)
        return [(g.granted, g.expires, g.halves / 2) for g in self._grants(employee_id, until)]

    def _grants(self, employee_id: str, until: date) -> list[_Grant]:
        hired = self._hired[employee_id]
        result = []
        for k in itertools.count():
            granted = _add_months(hired, 6 + 12 * k)
            if granted > until:
                break
            days = GRANT_TABLE[min(k, len(GRANT_TABLE) - 1)]
            expires = _add_months(granted, 12 * VALID_YEARS)
            result.append(_Grant(granted, expires, days * 2))
        return result

    # ---- 消化の割り当て ----

    def _active(self, employee_id: str) -> list[_Request]:
        return [
            r for r in self._requests.values()
            if r.employee == employee_id and r.status in (PENDING, APPROVED)
        ]

    def _allocate(self, employee_id: str, requests: list[_Request], horizon: date) -> tuple[list[_Grant], list[int]]:
        """申請を休暇日順に、その日に有効で期限の早い付与分から割り当てる。

        戻り値は (付与分の一覧, 各付与分の使用量[半日])。割り当てられない申請があれば LeaveError。
        """
        last = max([horizon] + [r.leave_date for r in requests])
        grants = self._grants(employee_id, last)
        used = [0] * len(grants)
        for r in sorted(requests, key=lambda r: (r.leave_date, r.rid)):
            need = r.halves
            candidates = sorted(
                (i for i, g in enumerate(grants) if g.valid_on(r.leave_date)),
                key=lambda i: (grants[i].expires, grants[i].granted),
            )
            for i in candidates:
                take = min(need, grants[i].halves - used[i])
                used[i] += take
                need -= take
                if need == 0:
                    break
            if need:
                raise LeaveError(f"{r.leave_date} 時点の有給残日数が足りません")
        return grants, used

    def balance(self, employee_id: str, on: date) -> float:
        self._require_employee(employee_id)
        grants, used = self._allocate(employee_id, self._active(employee_id), on)
        halves = sum(g.halves - u for g, u in zip(grants, used) if g.valid_on(on))
        return halves / 2

    # ---- 申請・承認・取消 ----

    def apply(self, employee_id: str, leave_date: date, unit: str = "day", today: date | None = None) -> str:
        self._require_employee(employee_id)
        if unit not in UNITS:
            raise LeaveError(f"申請単位は day か half です: {unit!r}")
        if not isinstance(leave_date, date) or not isinstance(today, date):
            raise LeaveError("日付が不正です")
        if leave_date < today:
            raise LeaveError("過去の日付は申請できません")

        active = self._active(employee_id)
        same_day = sum(r.halves for r in active if r.leave_date == leave_date)
        if same_day + UNITS[unit] > UNITS["day"]:
            raise LeaveError(f"{leave_date} にはすでに申請があります")

        rid = f"R{len(self._requests) + 1:05d}"
        req = _Request(rid, employee_id, leave_date, unit, UNITS[unit])
        self._allocate(employee_id, active + [req], today)  # 足りなければ LeaveError（状態は未変更）
        self._requests[rid] = req
        return rid

    def _require_request(self, rid: str) -> _Request:
        try:
            return self._requests[rid]
        except (KeyError, TypeError):
            raise LeaveError(f"申請 {rid} は存在しません") from None

    def approve(self, rid: str) -> None:
        req = self._require_request(rid)
        if req.status != PENDING:
            raise LeaveError(f"申請 {rid} は承認待ちではありません（{req.status}）")
        req.status = APPROVED

    def cancel(self, rid: str, by: str, today: date) -> None:
        req = self._require_request(rid)
        if by not in ACTORS:
            raise LeaveError(f"取消者は employee か manager です: {by!r}")
        if not isinstance(today, date):
            raise LeaveError("日付が不正です")
        if req.status == CANCELLED:
            raise LeaveError(f"申請 {rid} はすでに取り消されています")
        if req.status == APPROVED and today >= req.leave_date:
            raise LeaveError("承認済みの申請は休暇日の前日までしか取り消せません")
        req.status = CANCELLED

    def status(self, rid: str) -> str:
        return self._require_request(rid).status
