"""4.1 従業員登録と残日数照会（要件 1, 3, 4）。"""
from datetime import date

import pytest

from leave2.ledger import Ledger, LeaveError

HIRED = date(2024, 4, 1)


@pytest.fixture
def lg():
    lg = Ledger()
    lg.add_employee("E001", hired=HIRED)
    return lg


def test_1_1_registered_employee_can_be_queried(lg):
    assert lg.balance("E001", on=HIRED) == 0


def test_1_2_duplicate_registration_rejected_and_original_kept(lg):
    with pytest.raises(LeaveError):
        lg.add_employee("E001", hired=date(2020, 1, 1))
    assert lg.balance("E001", on=date(2024, 10, 1)) == 10  # 元の入社日のまま


def test_1_3_unknown_employee_balance_rejected(lg):
    with pytest.raises(LeaveError):
        lg.balance("E999", on=date(2026, 12, 1))


def test_4_4_zero_before_first_grant(lg):
    assert lg.balance("E001", on=date(2024, 9, 30)) == 0
    assert lg.balance("E001", on=date(2020, 1, 1)) == 0


def test_2_1_first_grant_on_grant_day(lg):
    assert lg.balance("E001", on=date(2024, 10, 1)) == 10


def test_3_2_carry_over_adds_next_grant(lg):
    assert lg.balance("E001", on=date(2025, 10, 1)) == 21
    assert lg.balance("E001", on=date(2026, 9, 30)) == 21


def test_3_1_expiry_boundary(lg):
    # 2024-10-01 付与の10日は 2026-09-30 まで有効、2026-10-01 に失効
    assert lg.balance("E001", on=date(2026, 10, 1)) == 11 + 12


def test_4_5_balance_is_numeric_float(lg):
    value = lg.balance("E001", on=date(2026, 12, 1))
    assert isinstance(value, float)
    assert value == 23.0


def test_example_in_requirement_doc():
    lg = Ledger()
    lg.add_employee("E001", hired=date(2024, 4, 1))
    assert lg.balance("E001", on=date(2026, 12, 1)) == 23  # 11（2025付与）+ 12（2026付与）


def test_8_2_balance_is_deterministic(lg):
    on = date(2027, 3, 3)
    assert lg.balance("E001", on=on) == lg.balance("E001", on=on)


def test_month_end_hire_first_grant():
    lg = Ledger()
    lg.add_employee("E002", hired=date(2024, 8, 31))
    assert lg.balance("E002", on=date(2025, 2, 27)) == 0
    assert lg.balance("E002", on=date(2025, 2, 28)) == 10
