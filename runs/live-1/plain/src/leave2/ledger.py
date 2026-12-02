"""有給休暇の付与・申請・承認・却下・取消を管理する台帳。

社内ルール（人事確認済み）:
- 付与: 入社日の6か月後に10日、以後1年ごとに 11, 12, 14, 16, 18, 20日（以降20日）。
  出勤率8割は全員満たすものとみなす。6か月後などの同日がない月は月末日に付与。
- 有効期限: 付与日から2年（次々回の付与日の前日まで）。繰越上限なし。
- 消化順: 古い付与分から。
- 単位: "day"=1日, "half"=0.5日。回数上限なし。同一日の申請は合計1日まで。
- 申請日: 過去日の事後申請も可。前借り不可（休暇日時点で有効な付与分から充当できること）。
- 承認・却下: 承認待ちの申請のみ。却下・取消した分は残日数に戻る
  （ただし戻り先の付与分が期限切れなら消滅）。
- 取消: 本人は承認待ちの申請のみ取消可。上長は承認待ち・承認済みとも取消可。
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

__all__ = ["Ledger", "LeaveError"]

GRANT_DAYS = [10, 11, 12, 14, 16, 18, 20]  # 6か月, 1年6か月, ..., 6年6か月以降
UNITS = {"day": 2, "half": 1}  # 内部は半日単位の整数で扱う

PENDING, APPROVED, REJECTED, CANCELLED = "pending", "approved", "rejected", "cancelled"
ACTIVE = (PENDING, APPROVED)


class LeaveError(Exception):
    """できない操作。送出時、台帳の状態は変わらない。"""


def _add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    y += d.year
    m += 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


@dataclass(frozen=True)
class _Grant:
    granted: date
    expires: date  # この日以降は使えない（排他的な終端）
    halves: int

    def valid_on(self, d: date) -> bool:
        return self.granted <= d < self.expires


@dataclass
class _Request:
    id: str
    emp: str
    day: date
    halves: int
    status: str = PENDING


class Ledger:
    def __init__(self) -> None:
        self._hired: dict[str, date] = {}
        self._requests: dict[str, _Request] = {}
        self._seq = 0

    # ---- 従業員・付与 ----
    def add_employee(self, emp_id: str, hired: date) -> None:
        if not isinstance(emp_id, str) or not emp_id:
            raise LeaveError("従業員IDが不正です")
        if not isinstance(hired, date):
            raise LeaveError("入社日が不正です")
        if emp_id in self._hired:
            raise LeaveError(f"従業員 {emp_id} は登録済みです")
        self._hired[emp_id] = hired

    def _hire_date(self, emp_id: str) -> date:
        try:
            return self._hired[emp_id]
        except KeyError:
            raise LeaveError(f"従業員 {emp_id} は未登録です") from None

    def _grants(self, emp_id: str, until: date) -> list[_Grant]:
        """until 以前に付与された付与分（古い順）。"""
        hired = self._hire_date(emp_id)
        grants = []
        k = 0
        while True:
            g = _add_months(hired, 6 + 12 * k)
            if g > until:
                return grants
            exp = _add_months(hired, 6 + 12 * (k + 2))
            grants.append(_Grant(g, exp, 2 * GRANT_DAYS[min(k, len(GRANT_DAYS) - 1)]))
            k += 1

    # ---- 充当計算 ----
    def _allocate(self, emp_id: str, requests: list[_Request], until: date = date.min):
        """有効な申請を休暇日順に、古い付与分から充当する。

        付与分の有効期間はすべて同じ長さなので、休暇日順・古い順の貪欲法で
        充当できない申請があれば、どんな充当でも不可能。
        戻り値: (付与分リスト, 各付与分の使用半日数)。不可能なら LeaveError。
        """
        active = sorted((r for r in requests if r.emp == emp_id and r.status in ACTIVE),
                        key=lambda r: (r.day, int(r.id[1:])))
        last = max((r.day for r in active), default=date.min)
        grants = self._grants(emp_id, max(last, until))
        used = [0] * len(grants)
        for r in active:
            need = r.halves
            for i, g in enumerate(grants):
                if need == 0:
                    break
                if g.valid_on(r.day):
                    take = min(need, g.halves - used[i])
                    used[i] += take
                    need -= take
            if need:
                raise LeaveError(f"{r.day} 時点の有給残日数が足りません")
        return grants, used

    def balance(self, emp_id: str, on: date) -> float:
        """on 時点で使える残日数（承認待ち・承認済みの申請分を引いた値）。"""
        self._hire_date(emp_id)
        grants, used = self._allocate(emp_id, list(self._requests.values()), until=on)
        return sum(g.halves - u for g, u in zip(grants, used) if g.valid_on(on)) / 2

    # ---- 申請・承認・却下・取消 ----
    def apply(self, emp_id: str, day: date, unit: str = "day", today: date | None = None) -> str:
        hired = self._hire_date(emp_id)
        if not isinstance(day, date):
            raise LeaveError("休暇日が不正です")
        if unit not in UNITS:
            raise LeaveError('unit は "day" か "half" です')
        if day < hired:
            raise LeaveError("入社日より前の日は申請できません")
        halves = UNITS[unit]
        same_day = sum(r.halves for r in self._requests.values()
                       if r.emp == emp_id and r.day == day and r.status in ACTIVE)
        if same_day + halves > 2:
            raise LeaveError(f"{day} はすでに申請済みです（同じ日は合計1日まで）")
        rid = f"R{self._seq + 1}"
        req = _Request(rid, emp_id, day, halves)
        self._allocate(emp_id, [*self._requests.values(), req])  # 不足なら例外（状態は未変更）
        self._seq += 1
        self._requests[rid] = req
        return rid

    def _get(self, rid: str) -> _Request:
        try:
            return self._requests[rid]
        except KeyError:
            raise LeaveError(f"申請 {rid} は存在しません") from None

    def status(self, rid: str) -> str:
        return self._get(rid).status

    def approve(self, rid: str) -> None:
        r = self._get(rid)
        if r.status != PENDING:
            raise LeaveError(f"申請 {rid} は承認待ちではありません（{r.status}）")
        r.status = APPROVED

    def reject(self, rid: str) -> None:
        r = self._get(rid)
        if r.status != PENDING:
            raise LeaveError(f"申請 {rid} は承認待ちではありません（{r.status}）")
        r.status = REJECTED

    def cancel(self, rid: str, by: str, today: date | None = None) -> None:
        r = self._get(rid)
        if by not in ("employee", "manager"):
            raise LeaveError('by は "employee" か "manager" です')
        if r.status not in ACTIVE:
            raise LeaveError(f"申請 {rid} は取り消せません（{r.status}）")
        if by == "employee" and r.status != PENDING:
            raise LeaveError("承認済みの申請は本人では取り消せません（上長に依頼してください）")
        r.status = CANCELLED
