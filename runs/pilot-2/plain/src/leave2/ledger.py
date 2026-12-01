"""有給休暇の付与・申請・承認・取消を管理する台帳。

社内ルール（人事確認済み）
- 入社日から6か月後に初回付与、以後1年ごとに付与（法定日数、出勤率8割は全員満たす扱い）。
- 応当日がない月（例：8/31入社の6か月後）はその月の末日とする。
- 有効期限は付与日から2年。2年後の同じ日からは使えない。
- 使う順番は期限が近い付与分から。繰越の上限は設けない。
- 申請単位は1日または半日（0.5日）。同じ日に半日2回で1日分は可、それを超える重複はエラー。
- 半日休は1年度（付与日から次の付与日の前日まで）に10回まで。
- 申請できるのは今日以降の日。休む日の時点で有効な付与分だけを使える（前借り不可）。
- 残日数は申請した時点で減らす（承認待ちも減る）。取消で戻す。
- 承認できるのは承認待ちのみ。却下操作はない。
- 取消：承認待ちは本人・上長とも可、承認済みは上長のみ可。休む日が今日より前なら誰も取り消せない。
- 失敗した操作は LeaveError を送出し、状態を変えない。
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime

__all__ = ["Ledger", "LeaveError"]

# 週5日勤務の法定付与日数（勤続6か月、1年6か月、...、6年6か月以上）
_GRANT_DAYS = (10, 11, 12, 14, 16, 18, 20)
_VALID_YEARS = 2
_HALF_DAY_LIMIT_PER_YEAR = 10
_UNITS = {"day": 2, "half": 1}  # 内部では半日=1単位で数える

PENDING = "pending"
APPROVED = "approved"
CANCELLED = "cancelled"


class LeaveError(Exception):
    """できない操作を表す例外。"""


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _check_date(value, name: str) -> date:
    if isinstance(value, datetime) or not isinstance(value, date):
        raise LeaveError(f"{name} は datetime.date で指定してください")
    return value


@dataclass(frozen=True)
class _Grant:
    granted: date
    expires: date  # この日からは使えない
    units: int     # 半日単位

    def valid_on(self, d: date) -> bool:
        return self.granted <= d < self.expires


@dataclass
class _Request:
    rid: str
    emp: str
    day: date
    units: int
    status: str = PENDING

    @property
    def active(self) -> bool:
        return self.status != CANCELLED


class Ledger:
    def __init__(self) -> None:
        self._hired: dict[str, date] = {}
        self._requests: dict[str, _Request] = {}
        self._seq = 0

    # ---- 従業員・付与 -------------------------------------------------
    def add_employee(self, emp_id: str, hired: date) -> None:
        if not isinstance(emp_id, str) or not emp_id:
            raise LeaveError("従業員IDが不正です")
        _check_date(hired, "hired")
        if emp_id in self._hired:
            raise LeaveError(f"従業員 {emp_id} は登録済みです")
        self._hired[emp_id] = hired

    def _hired_of(self, emp_id: str) -> date:
        try:
            return self._hired[emp_id]
        except (KeyError, TypeError):
            raise LeaveError(f"従業員 {emp_id} は未登録です") from None

    def _grant_date(self, hired: date, n: int) -> date:
        return _add_months(hired, 6 + 12 * n)

    def _grants_until(self, emp_id: str, until: date) -> list[_Grant]:
        """until 以前に付与された分（期限切れも含む）を古い順に返す。"""
        hired = self._hired_of(emp_id)
        grants = []
        n = 0
        while True:
            g = self._grant_date(hired, n)
            if g > until:
                return grants
            days = _GRANT_DAYS[min(n, len(_GRANT_DAYS) - 1)]
            grants.append(_Grant(g, _add_months(g, 12 * _VALID_YEARS), days * 2))
            n += 1

    def _leave_year(self, emp_id: str, d: date) -> tuple[date, date] | None:
        """d を含む年度（付与日〜次の付与日の前日）。初回付与前なら None。"""
        hired = self._hired_of(emp_id)
        n = 0
        start = self._grant_date(hired, 0)
        if d < start:
            return None
        while True:
            nxt = self._grant_date(hired, n + 1)
            if d < nxt:
                return start, nxt
            start, n = nxt, n + 1

    # ---- 割当て ---------------------------------------------------------
    def _allocate(self, emp_id: str, requests: list[_Request]):
        """有効な申請を付与分に割り当てる。

        休む日の早い順に、その日に有効な付与分のうち期限が近いものから使う
        （区間と点の貪欲割当てで、割当て可能なら必ず見つかる）。
        戻り値：(付与分のリスト, 各付与分の使用単位数)。割当て不能なら None。
        """
        last = max((r.day for r in requests), default=None)
        grants = self._grants_until(emp_id, last) if last else []
        used = [0] * len(grants)
        for r in sorted(requests, key=lambda r: (r.day, r.rid)):
            need = r.units
            for i, g in enumerate(grants):
                if need == 0:
                    break
                if g.valid_on(r.day):
                    take = min(need, g.units - used[i])
                    used[i] += take
                    need -= take
            if need:
                return None
        return grants, used

    def _active_requests(self, emp_id: str) -> list[_Request]:
        return [r for r in self._requests.values() if r.emp == emp_id and r.active]

    # ---- 公開API --------------------------------------------------------
    def balance(self, emp_id: str, on: date) -> float:
        """on 時点で使える残日数（承認待ちの分も引いた値）。"""
        _check_date(on, "on")
        self._hired_of(emp_id)
        reqs = self._active_requests(emp_id)
        result = self._allocate(emp_id, reqs)
        assert result is not None  # 申請時に割当て可能性を確認済み
        alloc_grants, used = result
        used_by_grant = {g.granted: u for g, u in zip(alloc_grants, used)}
        total = 0
        for g in self._grants_until(emp_id, on):
            if g.valid_on(on):
                total += g.units - used_by_grant.get(g.granted, 0)
        return total / 2

    def apply(self, emp_id: str, day: date, unit: str, today: date) -> str:
        self._hired_of(emp_id)
        _check_date(day, "day")
        _check_date(today, "today")
        if unit not in _UNITS:
            raise LeaveError('unit は "day" か "half" です')
        if day < today:
            raise LeaveError("過去の日は申請できません")
        units = _UNITS[unit]

        active = self._active_requests(emp_id)
        same_day = sum(r.units for r in active if r.day == day)
        if same_day + units > 2:
            raise LeaveError(f"{day} は既に申請済みです")

        if unit == "half":
            year = self._leave_year(emp_id, day)
            if year is None:
                raise LeaveError("有給休暇がまだ付与されていません")
            start, end = year
            halves = sum(1 for r in active if r.units == 1 and start <= r.day < end)
            if halves >= _HALF_DAY_LIMIT_PER_YEAR:
                raise LeaveError("半日休は1年度に10回までです")

        new = _Request(rid=f"R{self._seq + 1:05d}", emp=emp_id, day=day, units=units)
        if self._allocate(emp_id, active + [new]) is None:
            raise LeaveError("残日数が足りません")
        self._seq += 1
        self._requests[new.rid] = new
        return new.rid

    def _request(self, rid: str) -> _Request:
        try:
            return self._requests[rid]
        except (KeyError, TypeError):
            raise LeaveError(f"申請 {rid} はありません") from None

    def approve(self, rid: str) -> None:
        r = self._request(rid)
        if r.status != PENDING:
            raise LeaveError(f"申請 {rid} は承認待ちではありません（{r.status}）")
        r.status = APPROVED

    def cancel(self, rid: str, by: str, today: date) -> None:
        r = self._request(rid)
        _check_date(today, "today")
        if by not in ("employee", "manager"):
            raise LeaveError('by は "employee" か "manager" です')
        if r.status == CANCELLED:
            raise LeaveError(f"申請 {rid} は取消済みです")
        if r.day < today:
            raise LeaveError("休む日が過ぎた申請は取り消せません")
        if r.status == APPROVED and by != "manager":
            raise LeaveError("承認済みの申請は上長だけが取り消せます")
        r.status = CANCELLED

    def status(self, rid: str) -> str:
        """申請の状態（"pending" / "approved" / "cancelled"）。"""
        return self._request(rid).status
