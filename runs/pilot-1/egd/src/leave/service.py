"""有給休暇の申請を受け付ける。"""
from __future__ import annotations

from datetime import date, timedelta

from .holidays import is_day_off, is_supported
from .store import LeaveRequest, Store

HALVES = ("am", "pm")
UNITS = ("day", "am", "pm")


class LeaveError(Exception):
    """申請できないとき。状態は変わらない。"""


class LeaveService:
    def __init__(self, store: Store, today: date | None = None) -> None:
        self.store = store
        self._today = today

    @property
    def today(self) -> date:
        return self._today or date.today()

    def apply(self, employee_id: str, start: date, unit: str = "day",
              end: date | None = None) -> LeaveRequest:
        emp = self.store.get(employee_id)
        if emp is None:
            raise LeaveError(f"従業員 {employee_id} は登録されていません")
        if not isinstance(start, date) or (end is not None and not isinstance(end, date)):
            raise LeaveError("日付の指定が正しくありません")
        if unit not in UNITS:
            raise LeaveError(f"申請の単位が正しくありません：{unit}")

        if end is not None:
            if unit != "day":
                raise LeaveError("半日の申請に終了日は指定できません")
            if end < start:
                raise LeaveError("終了日が開始日より前です")
            kind = "period"
        else:
            end = start
            kind = unit

        if start < self.today:
            raise LeaveError("過去の日付は申請できません")
        if not (is_supported(start) and is_supported(end)):
            raise LeaveError("2026年・2027年以外の日付は申請できません")

        workdays = [d for d in _dates(start, end) if not is_day_off(d)]
        if not workdays:
            if kind == "period":
                raise LeaveError("期間に申請できる日（土日・祝日以外）がありません")
            raise LeaveError("土日・祝日は申請できません")

        halves = HALVES if kind in ("day", "period") else (kind,)
        slots = {(d, h) for d in workdays for h in halves}
        clash = sorted(slots & emp.taken)
        if clash:
            d, h = clash[0]
            raise LeaveError(f"{d.isoformat()}（{_label(h)}）はすでに申請済みです")

        days = len(slots) * 0.5
        if days > emp.balance:
            raise LeaveError(f"残日数が足りません（残り{emp.balance:.1f}日、申請{days:.1f}日）")

        req = LeaveRequest(employee_id, start, end, kind, days)
        emp.taken |= slots
        emp.balance -= days
        self.store.requests.append(req)
        return req


def _dates(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def _label(half: str) -> str:
    return "午前" if half == "am" else "午後"
