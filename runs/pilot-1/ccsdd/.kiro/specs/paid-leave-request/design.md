# 設計書：paid-leave-request（有給休暇の申請）

## Overview
**Purpose**：従業員が、有給休暇の残日数の範囲内で「1日」「半日（午前／午後）」「期間」の単位で有給休暇を申請できるようにする。
**Users**：従業員が簡単なWeb画面から、または他のプログラムが Python API（`LeaveService.apply`）から申請する。
**Impact**：新規機能。既存コードはテスト用の `conftest.py`（`src/` を import パスに追加）のみ。

### Goals
- 要件1〜7（`requirements.md`）をすべて満たす。
- 実装の約束どおりの呼び出し形（`leave.service.LeaveService` / `LeaveError`、`leave.store.Store` / `Employee`）を提供する。
- 拒否時は `LeaveError` を送出し、残日数と申請済みの日を一切変えない。

### Non-Goals
- ログイン認証、承認、申請の取消・変更、有給の付与・繰越・失効。
- データの永続化（プロセス終了で消える）、同時申請への対応。
- 2028年以降の祝日。

## Boundary Commitments

### This Spec Owns
- 営業日の判定（土日と、2026年・2027年の国民の祝日）と、申請可能範囲（今日〜2027-12-31、かつ祝日データの範囲内）の判定。
- 申請の規則：単位の検証、消費日数の計算、残日数の検査と減算、重なりの判定、過去日・範囲外の拒否。
- 従業員・残日数・申請済みの日（占有）・申請レコードのメモリ上の保持。
- 申請用の簡単なWeb画面（WSGIアプリ）と、画面用のサンプル従業員データ。

### Out of Boundary
- 従業員の登録画面、残日数の付与・変更の画面（呼び出し側が `Store.add` で登録する）。
- 認証・認可、承認フロー、取消、永続化、並行アクセス制御。
- 祝日データの自動更新（固定データ）。

### Allowed Dependencies
- Python 3.10以上の標準ライブラリのみ（`datetime`, `dataclasses`, `html`, `urllib.parse`, `wsgiref`）。テストは `pytest`。
- 依存の向き：`holidays` → `store` → `service` → `web`。左のモジュールは右を import しない。

### Revalidation Triggers
- `LeaveService.apply` の引数・戻り値・例外の形を変えるとき。
- `Employee` / `Store` の公開属性・メソッドを変えるとき。
- 祝日データの範囲（年）を変えるとき（申請可能範囲が変わる）。
- 永続化や同時申請を導入するとき（「検証してから一括で反映」の前提が変わる）。

## Architecture

### Architecture Pattern & Boundary Map

```mermaid
graph LR
    Browser --> WebApp
    Caller --> LeaveService
    WebApp --> LeaveService
    LeaveService --> Calendar
    LeaveService --> Store
    WebApp --> Store
```

- **Selected pattern**：単純な層構造（暦 → 保存 → サービス → Web）。業務規則は `LeaveService` だけが持ち、Web画面は入力の変換と表示だけを行う（7.7）。
- **New components rationale**：暦（祝日・営業日）は日付計算だけの純粋な関数群として分け、サービスから独立してテストできるようにする。

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| Frontend | サーバー側で生成するHTML（JavaScriptなし） | 申請フォーム、残日数・申請一覧の表示 | `html.escape` で出力をエスケープ |
| Backend | Python 3.10+ 標準ライブラリ | 申請の規則と状態 | 外部ライブラリなし |
| Web Runtime | `wsgiref.simple_server` | 画面の配信 | `python -m leave.web` で起動 |
| Data | メモリ（dict / list） | 従業員・占有・申請レコード | 永続化なし |
| Test | pytest | ユニット・結合・画面テスト | リポジトリ直下で `pytest` |

## File Structure Plan

### Directory Structure
```
src/
└── leave/
    ├── __init__.py      # パッケージ（公開名の再エクスポートはしない）
    ├── holidays.py      # Calendar：2026・2027年の祝日、営業日判定、祝日データ範囲
    ├── store.py         # Store / Employee / LeaveRecord：メモリ上の状態と一括反映
    ├── service.py       # LeaveService / LeaveError：申請の規則
    └── web.py           # WebApp：WSGIアプリ、サンプルデータ、起動エントリポイント
tests/
├── test_holidays.py     # 祝日・営業日のユニットテスト
├── test_store.py        # Store のユニットテスト
├── test_service.py      # 要件1〜6の受入観点テスト
└── test_web.py          # 要件7の画面テスト（WSGIを直接呼ぶ）
```

### Modified Files
- なし（`conftest.py` は変更しない）。

## System Flows

```mermaid
flowchart TD
    Start[apply呼び出し] --> Emp{従業員が登録済み}
    Emp -- いいえ --> Err[LeaveError 状態は不変]
    Emp -- はい --> Shape{単位と日付の形が正しい}
    Shape -- いいえ --> Err
    Shape -- はい --> Range{今日以降かつ祝日データ範囲内}
    Range -- いいえ --> Err
    Range -- はい --> Days[対象営業日とスロットに展開]
    Days --> Biz{営業日が1日以上で 1日 半日は営業日}
    Biz -- いいえ --> Err
    Biz -- はい --> Overlap{既存の占有と重なる}
    Overlap -- はい --> Err
    Overlap -- いいえ --> Bal{消費日数が残日数以下}
    Bal -- いいえ --> Err
    Bal -- はい --> Commit[Store commit 残日数減算 占有追加 記録]
```

- 検査はすべて状態を読むだけで、最後の `commit` だけが状態を変える（6.2, 3.7, 4.2）。

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1 | 1日申請を受け付け1.0日減算 | LeaveService, Store | `apply(unit="day")`, `Store.commit` | 申請フロー |
| 1.2 | 1日申請の土日祝は拒否 | LeaveService, Calendar | `is_business_day` | Biz判定 |
| 1.3 | 1日申請の重なり拒否 | LeaveService, Store | `Store.occupied_slots` | Overlap判定 |
| 2.1 | 半日申請を受け付け0.5日減算 | LeaveService, Store | `apply(unit="am"/"pm")` | 申請フロー |
| 2.2 | 半日申請の土日祝は拒否 | LeaveService, Calendar | `is_business_day` | Biz判定 |
| 2.3 | 同じ日・同じ時間帯は拒否 | LeaveService, Store | スロット占有 | Overlap判定 |
| 2.4 | 1日・期間申請済みの日への半日は拒否 | LeaveService, Store | スロット占有 | Overlap判定 |
| 2.5 | 午前＋午後は可 | LeaveService, Store | スロット占有 | Overlap判定 |
| 2.6 | 午前・午後以外の時間帯は拒否 | LeaveService | 単位の検証 | Shape判定 |
| 3.1 | 期間の営業日数だけ減算 | LeaveService, Calendar | `business_days_between` | Days展開 |
| 3.2 | 期間内の土日祝は消費・占有に含めない | LeaveService, Calendar | `business_days_between` | Days展開 |
| 3.3 | 端が土日祝でも営業日があれば可 | LeaveService | — | Days展開 |
| 3.4 | 営業日0日の期間は拒否 | LeaveService | — | Biz判定 |
| 3.5 | 終了日＜開始日は拒否 | LeaveService | 形の検証 | Shape判定 |
| 3.6 | 開始日＝終了日は1日扱い | LeaveService | — | Days展開 |
| 3.7 | 一部でも重なれば期間全体を拒否 | LeaveService, Store | スロット占有 | Overlap判定 |
| 3.8 | 期間と半日の同時指定は拒否 | LeaveService | 形の検証 | Shape判定 |
| 4.1 | 残日数不足は拒否 | LeaveService | 半日単位整数の比較 | Bal判定 |
| 4.2 | 期間で不足なら全体拒否 | LeaveService | — | Bal判定 |
| 4.3 | ちょうどなら可で残0 | LeaveService, Store | — | Bal判定 |
| 4.4 | 申請時点で減算 | Store | `Store.commit` | Commit |
| 4.5 | 0.5日単位で誤差なし | LeaveService, Store | 半日単位整数 | Bal判定 |
| 5.1 | 過去日は拒否 | LeaveService | `today` | Range判定 |
| 5.2 | 今日は可 | LeaveService | `today` | Range判定 |
| 5.3 | 祝日データ範囲外は拒否 | LeaveService, Calendar | `SUPPORTED_FIRST`, `SUPPORTED_LAST` | Range判定 |
| 6.1 | LeaveErrorと理由メッセージ | LeaveService | `LeaveError` | Err |
| 6.2 | 拒否時に状態不変 | LeaveService, Store | 検査後に一括commit | 全体 |
| 6.3 | 未登録の従業員は拒否 | LeaveService, Store | `Store.find` | Emp判定 |
| 6.4 | 受け付けた申請を記録 | Store | `LeaveRecord`, `Store.records_of` | Commit |
| 7.1 | 入力欄（従業員・単位・日付） | WebApp | `GET /` | 画面 |
| 7.2 | 受付表示と申請後の残日数 | WebApp | `POST /apply` | 画面 |
| 7.3 | 拒否理由の表示、残日数不変 | WebApp, LeaveService | `POST /apply` | 画面 |
| 7.4 | 残日数と申請一覧の表示 | WebApp, Store | `GET /?employee=` | 画面 |
| 7.5 | 日付形式不正・未入力はエラー | WebApp | 入力変換 | 画面 |
| 7.6 | ログイン認証なし | WebApp | — | 画面 |
| 7.7 | サービスと同じ規則 | WebApp → LeaveService | `apply` | 画面 |

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies | Contracts |
|-----------|--------------|--------|--------------|------------------|-----------|
| Calendar (`holidays.py`) | 暦 | 祝日・営業日・データ範囲 | 1.2, 2.2, 3.1–3.4, 5.3 | なし | Service |
| Store (`store.py`) | 状態 | 従業員・占有・記録の保持と一括反映 | 4.4, 6.2–6.4 | なし | Service, State |
| LeaveService (`service.py`) | 業務規則 | 申請の検証と確定 | 1–6 | Calendar (P0), Store (P0) | Service |
| WebApp (`web.py`) | 画面 | フォーム表示と申請の中継 | 7.1–7.7 | LeaveService (P0), Store (P0) | API |

### 暦

#### Calendar（`src/leave/holidays.py`）

| Field | Detail |
|-------|--------|
| Intent | 2026・2027年の国民の祝日と営業日を判定する |
| Requirements | 1.2, 2.2, 3.1, 3.2, 3.3, 3.4, 5.3 |

**Contracts**: Service [x]

```python
HOLIDAYS: frozenset[date]          # 2026年18日、2027年17日（振替休日・国民の休日を含む）
SUPPORTED_FIRST: date              # date(2026, 1, 1)
SUPPORTED_LAST: date               # date(2027, 12, 31)

def is_holiday(d: date) -> bool
def is_business_day(d: date) -> bool            # 土日でも祝日でもない
def business_days_between(start: date, end: date) -> list[date]   # 両端を含む、昇順。start > end なら空
def is_supported(d: date) -> bool               # SUPPORTED_FIRST <= d <= SUPPORTED_LAST
```
- 祝日一覧：2026年 1/1, 1/12, 2/11, 2/23, 3/20, 4/29, 5/3, 5/4, 5/5, 5/6, 7/20, 8/11, 9/21, 9/22, 9/23, 10/12, 11/3, 11/23。2027年 1/1, 1/11, 2/11, 2/23, 3/21, 3/22, 4/29, 5/3, 5/4, 5/5, 7/19, 8/11, 9/20, 9/23, 10/11, 11/3, 11/23。

### 状態

#### Store（`src/leave/store.py`）

| Field | Detail |
|-------|--------|
| Intent | 従業員、申請済みの占有、申請レコードをメモリ上に持ち、確定時に一括で反映する |
| Requirements | 4.4, 6.2, 6.3, 6.4 |

**Contracts**: Service [x] / State [x]

```python
Slot = Literal["am", "pm"]

@dataclass
class Employee:
    id: str
    name: str
    balance: float                 # 残日数（日）

@dataclass(frozen=True)
class LeaveRecord:
    employee_id: str
    unit: Literal["day", "am", "pm", "period"]
    start: date
    end: date                      # 1日・半日は start と同じ
    days: tuple[date, ...]         # 消費の対象となった営業日
    amount: float                  # 消費日数

class Store:
    def add(self, employee: Employee) -> None          # 同じIDの再登録は ValueError
    def get(self, employee_id: str) -> Employee        # 未登録は KeyError
    def find(self, employee_id: str) -> Employee | None
    def employees(self) -> list[Employee]              # 登録順
    def occupied_slots(self, employee_id: str, d: date) -> frozenset[Slot]
    def records_of(self, employee_id: str) -> list[LeaveRecord]   # 申請順
    def commit(self, record: LeaveRecord, slots: dict[date, frozenset[Slot]], new_balance: float) -> None
```
- **State model**：`占有[employee_id][date] = {"am","pm"} の部分集合`。1日・期間の各営業日は両方、半日は片方を占有する。
- **Invariants**：`commit` 以外は状態を変えない。`commit` は検査済みの値を受け取り、残日数・占有・記録を同時に更新する。
- **Concurrency**：同時申請は対象外（ロックなし）。

### 業務規則

#### LeaveService（`src/leave/service.py`）

| Field | Detail |
|-------|--------|
| Intent | 申請を検証し、すべての条件を満たすときだけ確定する |
| Requirements | 1.1–1.3, 2.1–2.6, 3.1–3.8, 4.1–4.5, 5.1–5.3, 6.1–6.4 |

**Contracts**: Service [x]

```python
class LeaveError(Exception): ...   # str(e) は日本語の拒否理由

class LeaveService:
    def __init__(self, store: Store, today: date | None = None) -> None   # None なら date.today()
    def apply(self, employee_id: str, start: date, end: date | None = None,
              unit: str = "day") -> LeaveRecord
```
- **単位の解釈**：
  - `end is None` かつ `unit == "day"` → 1日申請。
  - `end is None` かつ `unit in ("am", "pm")` → 半日申請。
  - `end` 指定かつ `unit == "day"` → 期間申請（`end == start` も可）。
  - `end` 指定かつ `unit` が `"am"`/`"pm"` → 拒否（3.8）。その他の `unit` → 拒否（2.6）。
- **検査順**（最初に当たった理由で拒否）：従業員の存在 → 引数の型（`date` であり `datetime` でない）と単位 → 終了日≧開始日 → 開始日≧今日 → 開始日・終了日が祝日データ範囲内 → 1日・半日は営業日、期間は営業日1日以上 → 重なり → 残日数。
- **残日数**：`need_half = 対象営業日数×2（半日は1）`、`have_half = floor(balance×2 + 1e-9)`。`need_half > have_half` なら拒否。確定後の残日数は `balance - need_half/2`（0.5の倍数の残日数では誤差なし）。
- **Postconditions**：成功時は `LeaveRecord` を返し、Store に反映済み。失敗時は `LeaveError` を送出し、Store は呼び出し前と同一。
- **主な拒否メッセージ**：「従業員が見つかりません」「過去の日付は申請できません」「申請できる期間（2026年1月1日〜2027年12月31日）の範囲外です」「土日・祝日は申請できません」「期間に営業日がありません」「終了日が開始日より前です」「すでに申請済みの日と重なっています」「残日数が足りません（必要: X日、残り: Y日）」「単位が正しくありません」。

### 画面

#### WebApp（`src/leave/web.py`）— 概要のみ

| Field | Detail |
|-------|--------|
| Intent | 申請フォームの表示と、フォーム入力を `LeaveService.apply` に中継して結果を表示する |
| Requirements | 7.1–7.7 |

**Contracts**: API [x]

| Method | Endpoint | Request | Response | Errors |
|--------|----------|---------|----------|--------|
| GET | `/?employee=<id>` | 選択中の従業員（省略時は先頭） | 200 HTML：従業員選択、残日数、申請一覧、フォーム | 未知のIDは先頭の従業員を表示 |
| POST | `/apply` | form: `employee`, `unit`（`day`/`am`/`pm`/`period`）, `start`, `end`（期間のみ） | 200 HTML：「申請しました」と申請後の残日数＋一覧 | 400 HTML：日付形式不正・未入力（7.5）、422 HTML：`LeaveError` の理由（7.3） |
| その他 | — | — | 404 / 405 | — |

```python
def create_app(store: Store, today: date | None = None) -> Callable   # WSGIアプリを返す
def sample_store() -> Store      # E001 佐藤 10.0日、E002 鈴木 5.0日、E003 高橋 0.5日
def main(host: str = "127.0.0.1", port: int = 8000) -> None   # python -m leave.web
```

**Implementation Notes**
- 日付は `<input type="date">`（`YYYY-MM-DD`）を `date.fromisoformat` で変換する。
- `today` は申請ごとに `date.today()` を使う（`create_app` に固定値を渡せばテストで固定できる）。
- すべての動的な文字列は `html.escape` を通す。認証はしない（7.6）。

## Data Models
- **集約**：従業員ごとに「残日数」「占有」「申請レコード」をひとまとまりとして扱い、`Store.commit` で同時に更新する。
- **不変条件**：
  - 残日数は0未満にならない。
  - 同じ従業員・同じ日付・同じスロットを2つの申請が占有しない。
  - 各 `LeaveRecord.amount` の合計＝初期残日数−現在の残日数。
  - 占有される日付はすべて営業日で、祝日データの範囲内。

## Error Handling
- **業務規則違反**：`LeaveError`（理由メッセージつき）。状態は変えない。画面では422で理由を表示。
- **入力形式の誤り**（画面）：日付の形式不正・未入力は400で表示し、サービスを呼ばない。
- **プログラムの誤用**（`Store.add` の重複ID など）：標準の例外（`ValueError` / `KeyError`）。
- 監視・ログは対象外（ローカルの簡単な画面のため）。

## Testing Strategy

### Unit Tests
- `test_holidays.py`：祝日の件数（2026年18日、2027年17日）と全日付、振替休日（2026-05-06, 2027-03-22）・国民の休日（2026-09-22）を含むこと、`business_days_between` が土日祝を除くこと（例：2026-12-28〜2027-01-04）。
- `test_store.py`：`add`/`get`/`find`、重複ID、`commit` が残日数・占有・記録を同時に更新すること。

### Integration Tests（サービス＋暦＋Store、要件ごと）
- 1日・半日・期間の受付と残日数（1.1, 2.1, 3.1, 3.6）。要求の呼び出し例（残 5.0 → 1.5）を再現する。
- 土日祝の1日・半日の拒否、端が休日の期間の受付、営業日0日の期間の拒否、終了日＜開始日の拒否（1.2, 2.2, 3.3–3.5）。
- 重なり：午前2回は拒否、午前＋午後は可、半日済みの日への1日は拒否、1日済みの日への半日は拒否、期間の一部重なりで全体拒否、期間内の休日は占有しない（1.3, 2.3–2.5, 3.2, 3.7）。
- 残日数：不足で拒否、ちょうどで残0、期間で不足なら全体拒否、0.5単位の繰り返しで誤差なし（4.1–4.5）。
- 日付：過去日拒否、今日は可、2028年・2025年の拒否（5.1–5.3）。
- 拒否時に残日数・占有・記録が変わらないことを、すべての拒否ケースで確認（6.2）。未登録従業員（6.3）、不正な単位・期間と半日の同時指定（2.6, 3.8）。

### E2E/UI Tests（WSGIを直接呼ぶ）
- `GET /` にフォーム・残日数・一覧が出る（7.1, 7.4）。
- `POST /apply` 成功で「申請しました」と申請後の残日数（7.2）、拒否で理由が出て残日数が変わらない（7.3）、日付未入力・不正形式で400（7.5）、期間申請も画面から行える（7.7）。

## Security Considerations
- 認証なし（要件7.6）。ローカルの簡単な画面として `127.0.0.1` で起動する。
- 出力はすべてHTMLエスケープし、入力値による画面の改ざんを防ぐ。
