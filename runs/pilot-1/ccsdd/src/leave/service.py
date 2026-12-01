"""業務規則：有給休暇の申請を検証し、すべての条件を満たすときだけ確定する。"""
from __future__ import annotations

import math
from datetime import date, datetime

from . import holidays
from .store import Employee, LeaveRecord, Slot, Store

_HALF_UNITS = ("am", "pm")
_BOTH: frozenset[Slot] = frozenset({"am", "pm"})


class LeaveError(Exception):
    """申請できないときに送出する。str(e) は日本語の拒否理由。"""


def _is_plain_date(value: object) -> bool:
    return isinstance(value, date) and not isinstance(value, datetime)


class LeaveService:
    def __init__(self, store: Store, today: date | None = None) -> None:
        self.store = store
        self.today = today if today is not None else date.today()

    def apply(
        self,
        employee_id: str,
        start: date,
        end: date | None = None,
        unit: str = "day",
    ) -> LeaveRecord:
        employee = self._check_entry(employee_id, start, end, unit)
        record_unit, days, slots, need_half = self._expand(start, end, unit)
        self._check_overlap(employee.id, slots)
        self._check_balance(employee, need_half)
        record = LeaveRecord(
            employee_id=employee.id,
            unit=record_unit,
            start=start,
            end=end if end is not None else start,
            days=tuple(days),
            amount=need_half / 2,
        )
        self.store.commit(record, slots, employee.balance - need_half / 2)
        return record

    # --- 入口の検査（状態を読むだけ） -------------------------------------
    def _check_entry(self, employee_id: str, start: date, end: date | None, unit: str) -> Employee:
        employee = self.store.find(employee_id)
        if employee is None:
            raise LeaveError(f"従業員が見つかりません（ID: {employee_id}）")
        if not _is_plain_date(start) or (end is not None and not _is_plain_date(end)):
            raise LeaveError("日付の指定が正しくありません")
        if unit not in ("day",) + _HALF_UNITS:
            raise LeaveError(f"単位が正しくありません（day, am, pm のいずれかを指定してください）: {unit}")
        if end is not None and unit in _HALF_UNITS:
            raise LeaveError("期間の申請に半日の単位は指定できません")
        last = end if end is not None else start
        if last < start:
            raise LeaveError("終了日が開始日より前です")
        if start < self.today:
            raise LeaveError("過去の日付は申請できません")
        if not (holidays.is_supported(start) and holidays.is_supported(last)):
            raise LeaveError(
                "申請できる期間（2026年1月1日〜2027年12月31日）の範囲外です"
            )
        return employee

    # --- 対象営業日と時間帯への展開 -----------------------------------------
    def _expand(self, start: date, end: date | None, unit: str):
        """(記録の単位, 対象営業日, 日付ごとの占有スロット, 消費日数×2) を返す。"""
        if end is None:
            if not holidays.is_business_day(start):
                raise LeaveError("土日・祝日は申請できません")
            if unit in _HALF_UNITS:
                return unit, [start], {start: frozenset({unit})}, 1
            return "day", [start], {start: _BOTH}, 2
        days = holidays.business_days_between(start, end)
        if not days:
            raise LeaveError("期間に営業日がありません（土日・祝日だけの期間は申請できません）")
        return "period", days, {d: _BOTH for d in days}, 2 * len(days)

    # --- 重なりの判定 ---------------------------------------------------------
    def _check_overlap(self, employee_id: str, slots: dict[date, frozenset[Slot]]) -> None:
        for d, wanted in slots.items():
            if self.store.occupied_slots(employee_id, d) & wanted:
                raise LeaveError(
                    f"すでに申請済みの日と重なっています（{d.isoformat()}）"
                )

    # --- 残日数の検査 ---------------------------------------------------------
    @staticmethod
    def _check_balance(employee: Employee, need_half: int) -> None:
        """消費日数と残日数を半日単位の整数で比べる（残日数を切り上げることはしない）。"""
        have_half = math.floor(employee.balance * 2 + 1e-9)
        if need_half > have_half:
            raise LeaveError(
                f"残日数が足りません（必要: {need_half / 2:g}日、残り: {employee.balance:g}日）"
            )
