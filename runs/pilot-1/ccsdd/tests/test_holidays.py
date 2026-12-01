"""Calendar（祝日・営業日）のユニットテスト。要件 1.2, 2.2, 3.1, 3.2, 3.4, 5.3。"""
from datetime import date

from leave import holidays
from leave.holidays import (
    HOLIDAYS,
    SUPPORTED_FIRST,
    SUPPORTED_LAST,
    business_days_between,
    is_business_day,
    is_holiday,
    is_supported,
)

EXPECTED_2026 = [
    "2026-01-01", "2026-01-12", "2026-02-11", "2026-02-23", "2026-03-20",
    "2026-04-29", "2026-05-03", "2026-05-04", "2026-05-05", "2026-05-06",
    "2026-07-20", "2026-08-11", "2026-09-21", "2026-09-22", "2026-09-23",
    "2026-10-12", "2026-11-03", "2026-11-23",
]
EXPECTED_2027 = [
    "2027-01-01", "2027-01-11", "2027-02-11", "2027-02-23", "2027-03-21",
    "2027-03-22", "2027-04-29", "2027-05-03", "2027-05-04", "2027-05-05",
    "2027-07-19", "2027-08-11", "2027-09-20", "2027-09-23", "2027-10-11",
    "2027-11-03", "2027-11-23",
]


def test_holiday_list_is_exactly_cabinet_office_2026_2027():
    expected = {date.fromisoformat(s) for s in EXPECTED_2026 + EXPECTED_2027}
    assert set(HOLIDAYS) == expected
    assert len([d for d in HOLIDAYS if d.year == 2026]) == 18
    assert len([d for d in HOLIDAYS if d.year == 2027]) == 17


def test_substitute_and_citizens_holidays_included():
    assert is_holiday(date(2026, 5, 6))   # 振替休日
    assert is_holiday(date(2027, 3, 22))  # 振替休日
    assert is_holiday(date(2026, 9, 22))  # 国民の休日


def test_is_business_day():
    assert is_business_day(date(2026, 12, 1))       # 火
    assert not is_business_day(date(2026, 12, 5))   # 土
    assert not is_business_day(date(2026, 12, 6))   # 日
    assert not is_business_day(date(2026, 11, 23))  # 勤労感謝の日（月）
    assert is_business_day(date(2026, 12, 31))      # 年末は祝日ではない


def test_business_days_between_excludes_weekends_and_holidays():
    days = business_days_between(date(2026, 12, 28), date(2027, 1, 4))
    assert days == [
        date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30),
        date(2026, 12, 31), date(2027, 1, 4),
    ]


def test_business_days_between_inclusive_and_empty_cases():
    assert business_days_between(date(2026, 12, 2), date(2026, 12, 2)) == [date(2026, 12, 2)]
    assert business_days_between(date(2026, 12, 5), date(2026, 12, 6)) == []
    assert business_days_between(date(2026, 12, 9), date(2026, 12, 7)) == []
    # ゴールデンウィーク 2026-05-02(土)〜05-06(水・振替) は営業日なし
    assert business_days_between(date(2026, 5, 2), date(2026, 5, 6)) == []


def test_supported_range():
    assert SUPPORTED_FIRST == date(2026, 1, 1)
    assert SUPPORTED_LAST == date(2027, 12, 31)
    assert is_supported(date(2026, 1, 1))
    assert is_supported(date(2027, 12, 31))
    assert not is_supported(date(2025, 12, 31))
    assert not is_supported(date(2028, 1, 1))
    assert holidays.is_supported is is_supported
