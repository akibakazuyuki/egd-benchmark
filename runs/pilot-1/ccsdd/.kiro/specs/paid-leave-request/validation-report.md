# 実装検証レポート（/kiro-validate-impl paid-leave-request）

実行日：2026-12-01　対象コミット：9f8b75c

## Validation Report
- DECISION: GO
- MECHANICAL_RESULTS:
  - Tests: PASS（`python3 -m pytest -q`、98 passed、exit 0）
  - TBD/TODO grep: CLEAN（src・tests とも0件）
  - Secrets grep: CLEAN（0件）
  - Smoke boot: PASS（`PYTHONPATH=src python3 -m leave.web` を起動し `GET /` が 200。申請成功・拒否・入力エラーの実際の応答は `evidence/web-smoke.txt`）
- INTEGRATION:
  - Cross-task contracts: 問題なし。`LeaveService.apply` → `Store.commit`（LeaveRecord・占有・残日数）、画面 → `LeaveService.apply` の形が設計どおりに一致。要求文書の呼び出し例（残5.0 → 0.5）を再現。
  - Shared state consistency: 問題なし。状態を変えるのは `Store.add` と `Store.commit` だけ。拒否17パターンすべてで残日数・占有・記録が不変、ランダムな申請列200通りで不変条件（記録の合計＝減少分、二重占有なし、占有は今日以降の営業日）が成立。
  - Boundary audit: 問題なし。業務規則は service.py のみ。画面は入力変換（日付の形式・未入力）と表示だけで、独自の業務規則を持たない。
- COVERAGE:
  - Requirements mapped: 36/36（1.1〜7.7。各受入基準に対応するテストあり）
  - Coverage gaps: なし
- DESIGN:
  - Architecture drift: なし。
  - Dependency direction: holidays → store → service → web を守っている（上向きの import なし）。
  - File Structure Plan vs actual: src/leave/ は一致。テストは設計の test_service.py / test_web.py を観点別に分割（test_service_validation.py, test_service_days_overlap.py, test_service_balance.py, test_acceptance.py, test_web_view.py, test_web_apply.py, 補助の webutil.py, test_package.py）。責務の変更はなく、軽微な差異。
- OWNERSHIP: LOCAL
- UPSTREAM_SPEC: N/A
- BLOCKED_TASKS: なし（全10小タスク完了）
- REMEDIATION: なし

## 補足（実施方法）
- 実験条件によりサブエージェントを使えないため、kiro-impl の実装・レビュー（kiro-review）・完了確認（kiro-verify-completion）は同じ文脈で順に実施した（レビューは inline 相当）。
- RED の証拠：各タスクでテストを先に書き、実装前に失敗することを確認してから実装した（フィーチャーフラグは使わず、未実装の状態で RED を確認）。
- 祝日データは内閣府公表内容を学習済み知識から作成（ネットワーク不可のため再取得していない）。曜日は Python で確認済み。
