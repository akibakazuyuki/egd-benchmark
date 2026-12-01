from datetime import date

import pytest

from leave2.grants import add_months, grant_schedule


# --- 2.1 月の加算と法定付与スケジュール -------------------------------------

@pytest.mark.parametrize(
    "d, months, expected",
    [
        (date(2024, 4, 1), 6, date(2024, 10, 1)),
        (date(2024, 8, 31), 6, date(2025, 2, 28)),
        (date(2023, 8, 31), 6, date(2024, 2, 29)),
        (date(2024, 3, 31), 1, date(2024, 4, 30)),
        (date(2024, 2, 29), 24, date(2026, 2, 28)),
        (date(2024, 1, 31), 13, date(2025, 2, 28)),
    ],
)
def test_add_months_clamps_to_month_end(d, months, expected):
    assert add_months(d, months) == expected


def test_statutory_schedule_days_and_dates():
    grants = grant_schedule(date(2024, 4, 1), through=date(2033, 12, 31))
    assert [(g.granted_on, g.halves // 2) for g in grants] == [
        (date(2024, 10, 1), 10),
        (date(2025, 10, 1), 11),
        (date(2026, 10, 1), 12),
        (date(2027, 10, 1), 14),
        (date(2028, 10, 1), 16),
        (date(2029, 10, 1), 18),
        (date(2030, 10, 1), 20),
        (date(2031, 10, 1), 20),
        (date(2032, 10, 1), 20),
        (date(2033, 10, 1), 20),
    ]
    assert [g.index for g in grants] == list(range(10))


def test_expiry_is_two_years_after_grant():
    g = grant_schedule(date(2024, 4, 1), through=date(2024, 10, 1))
    assert len(g) == 1
    assert g[0].expires_on == date(2026, 10, 1)


def test_schedule_through_is_inclusive_and_excludes_later_grants():
    hired = date(2024, 4, 1)
    assert grant_schedule(hired, through=date(2024, 9, 30)) == []
    assert len(grant_schedule(hired, through=date(2024, 10, 1))) == 1
    assert len(grant_schedule(hired, through=date(2025, 9, 30))) == 1


def test_month_end_hire_dates_are_computed_from_hire_date_not_accumulated():
    grants = grant_schedule(date(2023, 8, 31), through=date(2026, 12, 31))
    assert [g.granted_on for g in grants] == [
        date(2024, 2, 29),
        date(2025, 2, 28),
        date(2026, 2, 28),
    ]
    # 失効日も入社日起点：2024-02-29 付与 → 入社日 + 30か月 = 2026-02-28
    assert grants[0].expires_on == date(2026, 2, 28)
