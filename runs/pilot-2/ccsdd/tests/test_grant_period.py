from datetime import date

from leave2.grants import period_of


# --- 2.2 年度の判定 ---------------------------------------------------------

def test_period_before_first_grant_is_none():
    assert period_of(date(2024, 4, 1), date(2024, 9, 30)) is None


def test_period_boundaries():
    hired = date(2024, 4, 1)
    assert period_of(hired, date(2024, 10, 1)) == (date(2024, 10, 1), date(2025, 10, 1))
    assert period_of(hired, date(2025, 9, 30)) == (date(2024, 10, 1), date(2025, 10, 1))
    assert period_of(hired, date(2025, 10, 1)) == (date(2025, 10, 1), date(2026, 10, 1))
