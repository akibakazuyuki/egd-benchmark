# 調査と設計判断の記録

## Summary
- **Feature**: `paid-leave-request`
- **Discovery Scope**: New Feature（グリーンフィールド。既存コードは `conftest.py` のみ）。規模が小さく外部依存がないため、full discovery の手順のうち外部調査（WebSearch）は行わず、要件と実装の約束からの分析に絞った（実験条件によりネットワーク使用不可）。
- **Key Findings**:
  - 外部ライブラリを使えないため、Web画面は標準ライブラリの `wsgiref`（WSGI）で作る。WSGIアプリは関数として呼べるので、サーバーを起動せずにテストできる。
  - 祝日は2026年・2027年の内閣府公表分を固定データとして持つ。振替休日（2026-05-06、2027-03-22）と国民の休日（2026-09-22）を含めることが重要。
  - 残日数は0.5日単位なので、2進浮動小数点でも誤差なく表現できる。ただし比較と減算の安全のため、内部の計算は「半日単位の整数」で行う。

## Research Log

### 既存コードと実装の約束
- **Context**：呼び出し形が `task/requirement.md` で決まっている。
- **Findings**：
  - `from leave.service import LeaveService, LeaveError`、`from leave.store import Store, Employee`。
  - `Employee("E001", "佐藤", 5.0)`（id, name, balance の位置引数）、`store.add(...)`、`store.get(id).balance`。
  - `LeaveService(store, today=date(...))`、`apply(employee_id, date, unit="am"|"pm", end=date)`。
  - `conftest.py` が `src/` を `sys.path` に追加している → パッケージは `src/leave/`。テストは `tests/` に置き、リポジトリ直下から `pytest` を実行する。
- **Implications**：公開インタフェースはこの形に合わせ、名前を変えない。

### 祝日データ（2026年・2027年、内閣府公表）
- **Sources Consulted**：内閣府「国民の祝日について」の公表内容（学習済み知識。ネットワーク不可のため再取得していない）。曜日は Python の `datetime` で確認した。
- **Findings**：
  - 2026年：1/1, 1/12, 2/11, 2/23, 3/20, 4/29, 5/3, 5/4, 5/5, 5/6（振替休日）, 7/20, 8/11, 9/21, 9/22（国民の休日）, 9/23, 10/12, 11/3, 11/23
  - 2027年：1/1, 1/11, 2/11, 2/23, 3/21, 3/22（振替休日）, 4/29, 5/3, 5/4, 5/5, 7/19, 8/11, 9/20, 9/23, 10/11, 11/3, 11/23
- **Implications**：祝日データの範囲（2026-01-01〜2027-12-31）を外れる日付は申請不可（要件5.3）。

## Architecture Pattern Evaluation

| Option | Description | Strengths | Risks / Limitations | Notes |
|--------|-------------|-----------|---------------------|-------|
| 3層（暦 → 保存 → サービス → Web） | 暦計算、状態保持、業務規則、画面を別モジュールに分ける | 単純、テストしやすい、約束どおりのモジュール名 | 特になし | 採用 |
| ヘキサゴナル（ポート/アダプタ） | 保存先をインタフェースで抽象化 | 将来DBに替えやすい | 永続化は対象外で実装が1つしかない | 不採用（過剰） |

## Design Decisions

### Decision: 申請済みの日を「日付×時間帯（午前/午後）」の占有として持つ
- **Context**：1日・半日・期間の重なり判定（1.3, 2.3〜2.5, 3.7）を一つの規則で扱いたい。
- **Alternatives Considered**：
  1. 申請レコードを走査して単位ごとに場合分けする
  2. 各営業日を午前・午後の2スロットに分け、1日は両方、半日は片方を占有する
- **Selected Approach**：2。
- **Rationale**：「同じ日の午前＋午後は可」「1日と半日は重なる」が、スロット集合が交わるかどうかだけで判定できる（一般化）。
- **Trade-offs**：申請レコードとは別に占有の集合を持つが、どちらもStoreが一緒に更新するので不整合は起きない。

### Decision: 期間申請は「対象営業日の集合」に展開して判定・記録する
- **Context**：期間内の土日祝は消費にも占有にも含めない（3.2）。
- **Selected Approach**：期間を営業日のリストに展開し、各営業日を1日申請と同じく午前・午後の両方を占有する。開始日＝終了日の期間は1日申請と同じ結果になる（3.6）。

### Decision: 検証をすべて終えてから一度に状態を変える
- **Context**：拒否時に状態を変えない（6.2）。期間の一部だけ受け付けない（3.7, 4.2）。
- **Selected Approach**：`apply` はすべての検査を先に行い、通ったときだけ Store の `commit` を呼んで残日数の減算・占有の追加・レコード追加を行う。同時申請は対象外（人間の回答Q8）なのでロックは持たない。

### Decision: 残日数の内部計算は半日単位の整数
- **Context**：0.5日単位で誤差なく扱う（4.5）。
- **Selected Approach**：比較・減算は `round(balance * 2)` の整数で行い、結果を `float` に戻して `Employee.balance` に入れる。初期残日数が0.5の倍数でない場合でも、比較は `消費日数 <= balance` を厳密に行う（半日単位に丸めて残日数を増やすことはしない）。

### Decision（Build vs Adopt）: Web画面は `wsgiref` + サーバー側でHTMLを組み立てる
- **Alternatives**：Flask等（外部ライブラリ不可のため不採用）、`http.server` の BaseHTTPRequestHandler（テストにサーバー起動が必要）。
- **Selected Approach**：WSGIアプリ関数を作り、`wsgiref.simple_server` で起動する。テストは environ を組み立てて関数を直接呼ぶ。JavaScriptは使わない。

### Simplification
- 申請の取消・承認・永続化・認証は持たない。保存はメモリのみで、Storeの抽象化レイヤーは作らない。

## Risks & Mitigations
- 祝日データの誤り → 祝日一覧をテストで曜日・件数（2026年18日、2027年17日）まで確認する。
- 画面の入力値によるHTML注入 → 出力時に `html.escape` を必ず通す。
- 日付型の取り違え（`datetime` を渡されるなど） → サービスの入口で型を検査し `LeaveError` にする。

## References
- `task/requirement.md` — 共通要求と実装の約束
- 内閣府「国民の祝日について」— 2026年・2027年の祝日
