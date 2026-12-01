"""有給休暇の付与・申請・承認・取消を管理する台帳（C-001）。

日数は内部では「半日」を1とする整数で扱い、端数誤差を避ける。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

__all__ = ["Ledger", "LeaveError"]

# 勤続6か月から1年ごとの付与日数（労基法39条、週5日勤務）。7回目以降は20日。
GRANT_DAYS = (10, 11, 12, 14, 16, 18, 20)
VALID_YEARS = 2          # 付与分の有効期限（年）
HALF_DAY_LIMIT = 10      # 半日休の1年度あたりの上限回数（Gate 2 で5回から変更）
UNITS = {"day": 2, "half": 1}   # 半日単位
ACTORS = ("employee", "manager")

PENDING, APPROVED, CANCELLED = "pending", "approved", "cancelled"


class LeaveError(Exception):
    """できない操作。送出したとき台帳の状態は変わっていない。"""


def add_months(d: date, months: int) -> date:
    """d の months か月後の応当日。応当日がなければ翌月1日（民法143条の期間満了の翌日）。"""
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    m += 1
    try:
        return date(y, m, d.day)
    except ValueError:
        y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
        return date(y2, m2, 1)


@dataclass(frozen=True)
class Grant:
    index: int
    start: date      # 付与日（この日から使える）
    end: date        # 失効日（この日から使えない）
    halves: int

    def valid_on(self, d: date) -> bool:
        return self.start <= d < self.end


@dataclass
class Request:
    rid: str
    emp: str
    day: date
    unit: str
    status: str
    seq: int

    @property
    def halves(self) -> int:
        return UNITS[self.unit]

    @property
    def active(self) -> bool:
        return self.status != CANCELLED


def _check_date(value, name: str) -> date:
    # datetime は date のサブクラスだが、時刻つきは受け付けない
    if not isinstance(value, date) or hasattr(value, "hour"):
        raise LeaveError(f"{name} は date で指定してください: {value!r}")
    return value


class Ledger:
    def __init__(self) -> None:
        self._hired: dict[str, date] = {}
        self._requests: dict[str, Request] = {}
        self._seq = 0

    # ------------------------------------------------------------ 従業員・付与
    def add_employee(self, emp_id: str, hired: date) -> None:
        if not isinstance(emp_id, str) or not emp_id:
            raise LeaveError(f"従業員IDが不正です: {emp_id!r}")
        hired = _check_date(hired, "hired")
        if emp_id in self._hired:
            raise LeaveError(f"従業員 {emp_id} は登録済みです")
        self._hired[emp_id] = hired

    def _hired_of(self, emp_id) -> date:
        try:
            return self._hired[emp_id]
        except (KeyError, TypeError):
            raise LeaveError(f"従業員 {emp_id!r} は登録されていません") from None

    def _grants(self, emp_id: str, until: date) -> list[Grant]:
        """付与日が until 以前の付与分（古い順）。"""
        hired = self._hired_of(emp_id)
        out = []
        k = 0
        while True:
            start = add_months(hired, 6 + 12 * k)
            if start > until:
                return out
            days = GRANT_DAYS[min(k, len(GRANT_DAYS) - 1)]
            out.append(Grant(k, start, add_months(start, 12 * VALID_YEARS), days * 2))
            k += 1

    def _grant_year(self, emp_id: str, d: date) -> int:
        """d が属する年度（付与日から次の付与日の前日まで）。初回付与前は -1。"""
        grants = self._grants(emp_id, d)
        return grants[-1].index if grants else -1

    # ------------------------------------------------------------ 充当
    def _allocate(self, emp_id: str, requests: list[Request]) -> dict[int, int] | None:
        """有効な申請を取得日順に、取得日に有効で失効の早い付与分から充当する。

        返り値は付与分の index -> 充当した半日数。充当できない申請があれば None。
        点（取得日）を区間（有効期間）に割り当てる問題で、取得日順・失効の早い順の
        貪欲法は、充当できる組み合わせがあれば必ず見つける。
        """
        reqs = sorted((r for r in requests if r.active and r.emp == emp_id),
                      key=lambda r: (r.day, r.seq))
        if not reqs:
            return {}
        grants = self._grants(emp_id, reqs[-1].day)
        used = {g.index: 0 for g in grants}
        for r in reqs:
            need = r.halves
            for g in sorted((g for g in grants if g.valid_on(r.day)), key=lambda g: (g.end, g.start)):
                take = min(need, g.halves - used[g.index])
                used[g.index] += take
                need -= take
                if need == 0:
                    break
            if need:
                return None
        return used

    def balance(self, emp_id: str, on: date) -> float:
        """on の日に有効な付与分の残り（承認待ち・承認済みの申請を差し引いた値）。"""
        on = _check_date(on, "on")
        self._hired_of(emp_id)
        used = self._allocate(emp_id, list(self._requests.values()))
        assert used is not None, "台帳が不整合です"
        halves = sum(g.halves - used.get(g.index, 0)
                     for g in self._grants(emp_id, on) if g.valid_on(on))
        return halves / 2

    # ------------------------------------------------------------ 申請・承認・取消
    def apply(self, emp_id: str, day: date, unit: str = "day", today: date | None = None) -> str:
        self._hired_of(emp_id)
        if unit not in UNITS:
            raise LeaveError(f"unit は 'day' か 'half' です: {unit!r}")
        day = _check_date(day, "取得日")
        today = _check_date(today, "today")
        if day < today:
            raise LeaveError(f"過去の日 {day} は申請できません")
        mine = [r for r in self._requests.values() if r.active and r.emp == emp_id]
        if sum(r.halves for r in mine if r.day == day) + UNITS[unit] > 2:
            raise LeaveError(f"{day} の申請が1日を超えます")
        if unit == "half":
            year = self._grant_year(emp_id, day)
            n = sum(1 for r in mine if r.unit == "half" and self._grant_year(emp_id, r.day) == year)
            if n >= HALF_DAY_LIMIT:
                raise LeaveError(f"半日休は1年度{HALF_DAY_LIMIT}回までです")
        req = Request(f"R{self._seq + 1:06d}", emp_id, day, unit, PENDING, self._seq + 1)
        if self._allocate(emp_id, mine + [req]) is None:
            raise LeaveError(f"{day} に使える有給の残日数が足りません")
        self._seq += 1
        self._requests[req.rid] = req
        return req.rid

    def _request(self, rid) -> Request:
        try:
            return self._requests[rid]
        except (KeyError, TypeError):
            raise LeaveError(f"申請 {rid!r} はありません") from None

    def approve(self, rid: str) -> None:
        req = self._request(rid)
        if req.status != PENDING:
            raise LeaveError(f"申請 {rid} は承認待ちではありません（{req.status}）")
        req.status = APPROVED

    def cancel(self, rid: str, by: str, today: date) -> None:
        req = self._request(rid)
        if by not in ACTORS:
            raise LeaveError(f"by は 'employee' か 'manager' です: {by!r}")
        today = _check_date(today, "today")
        if req.status == CANCELLED:
            raise LeaveError(f"申請 {rid} は取消済みです")
        if req.day < today:
            raise LeaveError(f"休む日 {req.day} が過ぎているので取り消せません")
        if req.status == APPROVED and by != "manager":
            raise LeaveError("承認済みの申請は上長だけが取り消せます")
        req.status = CANCELLED
