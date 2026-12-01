from datetime import date

from leave2.allocation import Demand, allocate
from leave2.grants import Grant

OLD = Grant(index=0, granted_on=date(2024, 10, 1), expires_on=date(2026, 10, 1), halves=4)
NEW = Grant(index=1, granted_on=date(2025, 10, 1), expires_on=date(2027, 10, 1), halves=4)


def d(day, halves=2, seq=0):
    return Demand(day=day, halves=halves, seq=seq)


def test_no_demands_leaves_everything():
    assert allocate([OLD, NEW], []) == {0: 4, 1: 4}


def test_consumes_oldest_grant_first():
    assert allocate([OLD, NEW], [d(date(2025, 11, 1))]) == {0: 2, 1: 4}


def test_does_not_use_grant_not_yet_granted_on_leave_day():
    # 休暇日 2025-09-30 時点では NEW は未付与
    assert allocate([OLD, NEW], [d(date(2025, 9, 30), seq=i) for i in range(2)]) == {0: 0, 1: 4}
    assert allocate([OLD, NEW], [d(date(2025, 9, 30), seq=i) for i in range(3)]) is None


def test_does_not_use_expired_grant():
    # 失効日当日は OLD を使えない
    assert allocate([OLD, NEW], [d(date(2026, 10, 1))]) == {0: 4, 1: 2}
    # 失効日前日は OLD を使う
    assert allocate([OLD, NEW], [d(date(2026, 9, 30))]) == {0: 2, 1: 4}


def test_full_day_can_span_two_grants():
    demands = [d(date(2025, 11, 1), halves=1, seq=0), d(date(2025, 11, 2), seq=1),
               d(date(2025, 11, 3), seq=2)]
    # OLD 4 半日: 1 + 2 + 1（3件目の残り1半日は NEW）
    assert allocate([OLD, NEW], demands) == {0: 0, 1: 3}


def test_processes_by_leave_day_not_by_seq():
    # 受付順は後でも、休暇日が早い申請が先に古い付与を使う
    early = d(date(2025, 9, 1), seq=5)   # OLD しか使えない日
    lates = [d(date(2025, 11, 1), seq=i) for i in range(2)]
    # 休暇日順なら early が OLD、late 2件で OLD の残り2半日 + NEW 2半日
    assert allocate([OLD, NEW], lates + [early]) == {0: 0, 1: 2}


def test_shortage_returns_none():
    assert allocate([OLD], [d(date(2025, 1, 1), seq=i) for i in range(3)]) is None
    assert allocate([], [d(date(2025, 1, 1))]) is None
