# 課題2：有給休暇の付与・申請・承認・取消（共通要求）

各手法はこの文書だけを出発点にする。

## 要求

社内の有給休暇の管理を作りたい。

- 従業員ごとに、入社日と勤続年数に応じて有給休暇を付与する（日数は労働基準法の原則どおり。全員週5日勤務）。
- 有給には有効期限があり、使い切れなかった分は繰り越せる。
- 従業員は「1日」または「半日」で申請する。申請は上長が承認する。
- 申請は取り消せる。
- 細かい社内ルールは人事担当（人間役）に確認すること。

土日・祝日の扱いは今回は考えなくてよい（申請日はすべて勤務日とする）。Web画面は不要。

## 実装の約束（採点のため、全手法で共通）

- 言語はPython 3.10以上、外部ライブラリなし（テストのpytestは可）。
- `src/leave2/ledger.py` に置き、次の形で呼べること。

```python
from datetime import date
from leave2.ledger import Ledger, LeaveError

lg = Ledger()
lg.add_employee("E001", hired=date(2024, 4, 1))
lg.balance("E001", on=date(2026, 12, 1))          # その日時点で使える残日数（承認待ちの分も引いた値）
rid = lg.apply("E001", date(2026, 12, 2), unit="day", today=date(2026, 12, 1))   # unit は "day" か "half"
lg.approve(rid)
lg.cancel(rid, by="employee", today=date(2026, 12, 1))   # by は "employee" か "manager"
```

- できない操作は `LeaveError` を送出し、状態を変えない。
