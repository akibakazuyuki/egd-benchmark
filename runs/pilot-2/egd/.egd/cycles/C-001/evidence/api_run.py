import sys; sys.path.insert(0, "src")  # リポジトリのルートで実行する
from datetime import date
from leave2.ledger import Ledger, LeaveError
lg = Ledger()
lg.add_employee("E001", hired=date(2024, 4, 1))
print("balance 2026-12-01:", lg.balance("E001", on=date(2026, 12, 1)))
rid = lg.apply("E001", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))
print("apply ->", rid, "balance:", lg.balance("E001", on=date(2026, 12, 1)))
lg.approve(rid); print("approve -> balance:", lg.balance("E001", on=date(2026, 12, 1)))
try:
    lg.cancel(rid, by="employee", today=date(2026, 12, 1))
except LeaveError as e:
    print("cancel by employee -> LeaveError:", e)
lg.cancel(rid, by="manager", today=date(2026, 12, 1))
print("cancel by manager -> balance:", lg.balance("E001", on=date(2026, 12, 1)))
h = [lg.apply("E001", date(2026, 12, 2+i), unit="half", today=date(2026, 12, 1)) for i in range(10)]
try:
    lg.apply("E001", date(2026, 12, 10), unit="half", today=date(2026, 12, 1))
except LeaveError as e:
    print("11th half -> LeaveError:", e)
print("balance 2026-12-01:", lg.balance("E001", on=date(2026, 12, 1)))
