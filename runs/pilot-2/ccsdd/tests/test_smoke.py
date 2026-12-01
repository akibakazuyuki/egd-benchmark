from leave2.ledger import Ledger, LeaveError


def test_public_entry_point_is_importable():
    assert issubclass(LeaveError, Exception)
    assert Ledger() is not None
