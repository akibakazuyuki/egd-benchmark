"""暦：2026年・2027年の国民の祝日と営業日の判定。

祝日は内閣府公表分（振替休日・国民の休日を含む）。データの範囲外の年は扱わない。
"""
from __future__ import annotations

from datetime import date, timedelta

_HOLIDAY_STRINGS = (
    # 2026年
    "2026-01-01",  # 元日
    "2026-01-12",  # 成人の日
    "2026-02-11",  # 建国記念の日
    "2026-02-23",  # 天皇誕生日
    "2026-03-20",  # 春分の日
    "2026-04-29",  # 昭和の日
    "2026-05-03",  # 憲法記念日
    "2026-05-04",  # みどりの日
    "2026-05-05",  # こどもの日
    "2026-05-06",  # 振替休日
    "2026-07-20",  # 海の日
    "2026-08-11",  # 山の日
    "2026-09-21",  # 敬老の日
    "2026-09-22",  # 国民の休日
    "2026-09-23",  # 秋分の日
    "2026-10-12",  # スポーツの日
    "2026-11-03",  # 文化の日
    "2026-11-23",  # 勤労感謝の日
    # 2027年
    "2027-01-01",  # 元日
    "2027-01-11",  # 成人の日
    "2027-02-11",  # 建国記念の日
    "2027-02-23",  # 天皇誕生日
    "2027-03-21",  # 春分の日
    "2027-03-22",  # 振替休日
    "2027-04-29",  # 昭和の日
    "2027-05-03",  # 憲法記念日
    "2027-05-04",  # みどりの日
    "2027-05-05",  # こどもの日
    "2027-07-19",  # 海の日
    "2027-08-11",  # 山の日
    "2027-09-20",  # 敬老の日
    "2027-09-23",  # 秋分の日
    "2027-10-11",  # スポーツの日
    "2027-11-03",  # 文化の日
    "2027-11-23",  # 勤労感謝の日
)

HOLIDAYS: frozenset[date] = frozenset(date.fromisoformat(s) for s in _HOLIDAY_STRINGS)

SUPPORTED_FIRST: date = date(2026, 1, 1)
SUPPORTED_LAST: date = date(2027, 12, 31)


def is_holiday(d: date) -> bool:
    """国民の祝日（振替休日・国民の休日を含む）なら True。"""
    return d in HOLIDAYS


def is_business_day(d: date) -> bool:
    """土日でも祝日でもない日なら True。"""
    return d.weekday() < 5 and not is_holiday(d)


def business_days_between(start: date, end: date) -> list[date]:
    """start〜end（両端を含む）の営業日を昇順で返す。start > end なら空。"""
    days: list[date] = []
    d = start
    while d <= end:
        if is_business_day(d):
            days.append(d)
        d += timedelta(days=1)
    return days


def is_supported(d: date) -> bool:
    """祝日データの範囲（2026-01-01〜2027-12-31）に入っていれば True。"""
    return SUPPORTED_FIRST <= d <= SUPPORTED_LAST
