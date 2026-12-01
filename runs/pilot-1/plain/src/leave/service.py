"""有給休暇の申請ロジック。"""
from datetime import date, datetime

from . import holidays
from .store import LeaveRequest, Store

UNITS = ("day", "am", "pm")
_SLOTS = {"day": frozenset({"am", "pm"}), "am": frozenset({"am"}), "pm": frozenset({"pm"})}


class LeaveError(Exception):
    """申請できないとき。状態は変わらない。"""


def _as_date(value, name):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raise LeaveError(f"{name}は日付で指定してください")


class LeaveService:
    def __init__(self, store: Store, today: date | None = None):
        self.store = store
        self._today = today

    @property
    def today(self) -> date:
        return self._today if self._today is not None else date.today()

    def apply(self, employee_id: str, start: date, end: date | None = None,
              unit: str = "day") -> LeaveRequest:
        employee = self.store.get(employee_id)
        if employee is None:
            raise LeaveError(f"従業員 {employee_id} は存在しません")
        if unit not in UNITS:
            raise LeaveError(f"申請の単位が不正です: {unit!r}")
        start = _as_date(start, "開始日")
        if end is None:
            end = start
        else:
            end = _as_date(end, "終了日")
        if end < start:
            raise LeaveError("終了日が開始日より前です")
        if unit != "day" and end != start:
            raise LeaveError("半日の申請に期間は指定できません")
        if not (holidays.is_supported(start) and holidays.is_supported(end)):
            raise LeaveError("祝日データの範囲外の日付は申請できません")
        if start < self.today:
            raise LeaveError("過去の日付は申請できません")

        if start == end:
            if not holidays.is_workday(start):
                raise LeaveError(f"{start} は休日のため申請できません")
            dates = [start]
        else:
            dates = holidays.workdays(start, end)
            if not dates:
                raise LeaveError("期間に稼働日がありません")

        slots = _SLOTS[unit]
        taken = self._taken_slots(employee_id)
        for d in dates:
            if taken.get(d, frozenset()) & slots:
                raise LeaveError(f"{d} はすでに申請済みです")

        days = len(dates) * len(slots) * 0.5
        if days > employee.balance:
            raise LeaveError(
                f"残日数が足りません（残り {employee.balance:g} 日、申請 {days:g} 日）")

        request = LeaveRequest(employee_id, start, end, unit, days, tuple(dates))
        self.store.add_request(request)
        employee.balance -= days
        return request

    def _taken_slots(self, employee_id: str) -> dict[date, frozenset]:
        taken: dict[date, frozenset] = {}
        for r in self.store.requests(employee_id):
            for d in r.dates:
                taken[d] = taken.get(d, frozenset()) | _SLOTS[r.unit]
        return taken
