"""要件全体の受入確認：拒否時の状態不変（6.2）と不変条件（4.4, 4.5, 6.4, 2.3, 3.7）。"""
import random
from datetime import date, timedelta

import pytest

from leave import holidays
from leave.service import LeaveError, LeaveService
from leave.store import Employee, Store

TODAY = date(2026, 12, 1)


def prepared():
    """申請済みの状態を作る：12/2 1日、12/3 午前、12/7〜12/9 期間。残 3.5。"""
    store = Store()
    store.add(Employee("E001", "佐藤", 8.0))
    svc = LeaveService(store, today=TODAY)
    svc.apply("E001", date(2026, 12, 2))
    svc.apply("E001", date(2026, 12, 3), unit="am")
    svc.apply("E001", date(2026, 12, 7), end=date(2026, 12, 9))
    return store, svc


def full_state(store):
    days = [date(2026, 11, 1) + timedelta(n) for n in range(120)]
    return (
        store.get("E001").balance,
        store.records_of("E001"),
        {d: store.occupied_slots("E001", d) for d in days},
    )


REJECTIONS = {
    "1.2 土曜の1日": (("E001", date(2026, 12, 12)), {}),
    "1.2 祝日の1日": (("E001", date(2027, 1, 11)), {}),
    "1.3 1日の重なり": (("E001", date(2026, 12, 2)), {}),
    "1.3 半日済みの日に1日": (("E001", date(2026, 12, 3)), {}),
    "2.2 日曜の半日": (("E001", date(2026, 12, 13)), {"unit": "pm"}),
    "2.3 午前2回": (("E001", date(2026, 12, 3)), {"unit": "am"}),
    "2.4 期間済みの日に半日": (("E001", date(2026, 12, 8)), {"unit": "pm"}),
    "2.6 不正な時間帯": (("E001", date(2026, 12, 10)), {"unit": "night"}),
    "3.4 営業日なしの期間": (("E001", date(2026, 12, 12)), {"end": date(2026, 12, 13)}),
    "3.5 終了日が開始日より前": (("E001", date(2026, 12, 11)), {"end": date(2026, 12, 10)}),
    "3.7 期間の一部重なり": (("E001", date(2026, 12, 9)), {"end": date(2026, 12, 11)}),
    "3.8 期間と半日": (("E001", date(2026, 12, 10)), {"end": date(2026, 12, 11), "unit": "am"}),
    "4.1 残日数不足": (("E001", date(2026, 12, 14)), {"end": date(2026, 12, 17)}),
    "4.2 期間で不足": (("E001", date(2026, 12, 10)), {"end": date(2026, 12, 18)}),
    "5.1 過去日": (("E001", date(2026, 11, 30)), {}),
    "5.3 範囲外": (("E001", date(2028, 1, 4)), {}),
    "6.3 未登録の従業員": (("E404", date(2026, 12, 10)), {}),
}


@pytest.mark.parametrize("name", list(REJECTIONS))
def test_every_rejection_keeps_state_unchanged(name):  # 6.1, 6.2
    store, svc = prepared()
    assert store.get("E001").balance == 3.5
    before = full_state(store)
    args, kwargs = REJECTIONS[name]
    with pytest.raises(LeaveError) as ei:
        svc.apply(*args, **kwargs)
    assert str(ei.value)
    assert full_state(store) == before


def test_random_sequences_keep_invariants():  # 4.4, 4.5, 6.4, 2.3, 3.7
    rng = random.Random(20261201)
    for _ in range(200):
        store = Store()
        initial = rng.choice([0.0, 0.5, 1.0, 2.5, 5.0, 10.0])
        store.add(Employee("E001", "佐藤", initial))
        svc = LeaveService(store, today=TODAY)
        for _ in range(15):
            start = TODAY + timedelta(days=rng.randint(-2, 40))
            kind = rng.choice(["day", "am", "pm", "period"])
            try:
                if kind == "period":
                    svc.apply("E001", start, end=start + timedelta(days=rng.randint(-1, 6)))
                else:
                    svc.apply("E001", start, unit=kind)
            except LeaveError:
                pass
        records = store.records_of("E001")
        balance = store.get("E001").balance
        assert balance >= 0
        assert sum(r.amount for r in records) == initial - balance
        seen = {}
        for r in records:
            for d in r.days:
                assert holidays.is_business_day(d) and holidays.is_supported(d) and d >= TODAY
                slots = {"am", "pm"} if r.unit in ("day", "period") else {r.unit}
                assert not (seen.get(d, set()) & slots), "同じ日・同じ時間帯が二重に占有された"
                seen.setdefault(d, set()).update(slots)
        for d, slots in seen.items():
            assert store.occupied_slots("E001", d) == slots
