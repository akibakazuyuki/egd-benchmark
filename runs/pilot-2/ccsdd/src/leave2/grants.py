"""付与ルール：法定付与スケジュール、失効日、年度（他の自作モジュールに依存しない）。"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

# 週5日勤務の法定付与日数（勤続0.5年, 1.5年, ..., 6.5年以上）
GRANT_TABLE: tuple[int, ...] = (10, 11, 12, 14, 16, 18, 20)
FIRST_GRANT_MONTHS = 6
GRANT_INTERVAL_MONTHS = 12
VALID_MONTHS = 24


@dataclass(frozen=True)
class Grant:
    index: int        # 0 始まりの付与回数
    granted_on: date  # 付与日（この日から有効）
    expires_on: date  # 失効日（この日から無効）
    halves: int       # 付与量（半日単位。10日 = 20）


def add_months(d: date, months: int) -> date:
    """月数を加算する。応当日がない場合はその月の末日にする。"""
    total = d.year * 12 + (d.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(d.day, last))


def _grant_months(index: int) -> int:
    return FIRST_GRANT_MONTHS + GRANT_INTERVAL_MONTHS * index


def _grant(hired: date, index: int) -> Grant:
    days = GRANT_TABLE[min(index, len(GRANT_TABLE) - 1)]
    months = _grant_months(index)
    return Grant(
        index=index,
        granted_on=add_months(hired, months),
        expires_on=add_months(hired, months + VALID_MONTHS),
        halves=days * 2,
    )


def grant_schedule(hired: date, through: date) -> list[Grant]:
    """付与日が through 以前の付与を、付与日の昇順で返す。"""
    grants: list[Grant] = []
    index = 0
    while True:
        g = _grant(hired, index)
        if g.granted_on > through:
            return grants
        grants.append(g)
        index += 1


def period_of(hired: date, day: date) -> tuple[date, date] | None:
    """day を含む年度 [付与日, 次の付与日) を返す。最初の付与日より前なら None。"""
    if day < add_months(hired, _grant_months(0)):
        return None
    index = 0
    while add_months(hired, _grant_months(index + 1)) <= day:
        index += 1
    return add_months(hired, _grant_months(index)), add_months(hired, _grant_months(index + 1))
