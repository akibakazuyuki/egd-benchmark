# Design Document — paid-leave-ledger

## Overview
**Purpose**: 従業員ごとの有給休暇について、法定付与・有効期限・繰越・消化順を反映した残日数照会と、申請・承認・取消の受付を、Python から呼べるインメモリの台帳として提供する。
**Users**: 人事担当（従業員登録）、従業員（申請・取消・照会）、上長（承認・取消）。呼び出し側のプログラムが `leave2.ledger.Ledger` を使う。

### Goals
- requirements.md の 1.1〜8.2 をすべて満たす
- 公開API（`Ledger`, `LeaveError`, `add_employee` / `balance` / `apply` / `approve` / `cancel`）の呼び出し形を変えない
- エラー時は状態を一切変えない

### Non-Goals
- 永続化、画面、通知、祝日、比例付与、時間単位年休、年5日取得義務、退職処理、承認者の権限管理、却下機能

## Boundary Commitments

### This Spec Owns
- 付与スケジュールの計算（付与日、付与日数、失効日、年度）
- 有効な申請を付与分に充当する計算と、残日数の算出
- 申請のライフサイクル（承認待ち → 承認済み → 取消済み、承認待ち → 取消済み）と各操作の可否判定
- 公開API `leave2.ledger` と例外 `LeaveError`

### Out of Boundary
- データの保存・復元（プロセス終了で消える）
- 承認者・取消者が正当な人物かの確認（`by` は役割の宣言として受け取るだけ）
- 申請日・照会日の妥当性（土日祝か等）の確認。呼び出し側が渡す日付を信頼する

### Allowed Dependencies
- Python 3.10+ 標準ライブラリ（`datetime`, `dataclasses`, `calendar`, `typing`）のみ
- モジュールの依存方向：`grants` ← `allocation` ← `ledger`（右から左への import だけを許す。`grants` は他の自作モジュールを import しない）

### Revalidation Triggers
- 公開APIのシグネチャ、戻り値の型（`balance` は `float`、申請番号は `str`）の変更
- 付与表・有効期限・充当順の業務ルールの変更（全残日数が変わる）
- 申請状態の種類や遷移の変更

## Architecture

### Architecture Pattern & Boundary Map
```mermaid
graph TB
    Caller --> Ledger
    Ledger --> Allocation
    Ledger --> Grants
    Allocation --> Grants
```
- **Selected pattern**: 純粋関数のドメイン層（`grants`, `allocation`）と、状態を持つ薄いファサード（`Ledger`）。状態は入社日と申請だけで、付与・残数は都度計算する（research.md「イベント記録＋都度計算」）
- **Steering compliance**: 標準ライブラリのみ。日付は引数で受け取る。エラー時は状態不変

### Technology Stack
| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| Backend / Services | Python 3.10+ 標準ライブラリ | ドメインロジック | 外部依存なし |
| Data / Storage | インメモリ（dict） | 従業員と申請の保持 | 永続化なし |
| Test | pytest | 受入・単体テスト | ルートの `conftest.py` が `src/` をパスに加える |

## File Structure Plan

### Directory Structure
```
src/
└── leave2/
    ├── __init__.py      # パッケージ宣言のみ
    ├── grants.py        # 付与ルール：月加算（月末丸め）、付与表、付与スケジュール、年度判定
    ├── allocation.py    # 充当計算：有効な申請を付与分へ割り当て、付与ごとの残量を返す／不足を検出
    └── ledger.py        # 公開API：Ledger, LeaveError, 申請レコード、操作ごとの検証と状態遷移
tests/
├── test_grants.py       # 付与日・日数・失効日・月末丸め・年度の単体テスト
├── test_allocation.py   # 充当順・失効・未付与分・不足検出の単体テスト
└── test_ledger.py       # 要件 1〜8 の受入テスト（公開APIだけを使う）
```

### Modified Files
- なし（`conftest.py` は変更しない）

## System Flows

### 申請の状態遷移
```mermaid
stateDiagram-v2
    [*] --> Pending: apply
    Pending --> Approved: approve
    Pending --> Cancelled: cancel by employee or manager
    Approved --> Cancelled: cancel by manager
    Cancelled --> [*]
```
- 取消の共通条件：取消日 ≦ 休暇日（7.4）
- 従業員は承認済みを取り消せない（7.2）
- 承認・取消済みから他の状態へは遷移しない（6.2, 7.5）

## Requirements Traceability

| Requirement | Summary | Components | Interfaces |
|-------------|---------|------------|------------|
| 1.1, 1.2 | 登録・二重登録拒否 | Ledger | `add_employee` |
| 1.3 | 未登録IDの拒否 | Ledger | `balance`, `apply` |
| 2.1, 2.2, 2.4 | 法定付与表 | Grants | `grant_schedule` |
| 2.3 | 月末丸め | Grants | `add_months` |
| 3.1 | 2年で失効 | Grants | `Grant.expires` |
| 3.2, 3.3 | 繰越・古い順の充当 | Allocation | `allocate` |
| 4.1, 4.2, 4.3 | 照会日の残日数 | Ledger, Allocation | `balance` |
| 4.4 | 付与前は0 | Ledger, Grants | `balance` |
| 4.5 | 0.5日単位 | Ledger | `balance`（半日数 / 2） |
| 5.1, 5.2, 5.3 | 申請の記録・単位 | Ledger | `apply` |
| 5.4, 5.5 | 過去日・入社前の拒否 | Ledger | `apply` |
| 5.6 | 同日合計1日まで | Ledger | `apply` |
| 5.7 | 休暇日時点で付与済みの分で判定 | Allocation | `allocate` |
| 5.8 | 半日は年度10回まで | Ledger, Grants | `apply`, `period_of` |
| 6.1, 6.2, 6.3 | 承認 | Ledger | `approve` |
| 7.1〜7.6 | 取消の可否 | Ledger | `cancel` |
| 7.7 | 取消分の戻し（失効分は戻らない） | Allocation | `allocate`（取消済みを除外して再計算） |
| 7.8 | 取消済み半日を回数から除外 | Ledger | `apply` |
| 8.1 | エラー時は状態不変 | Ledger | 全操作（検証後に反映） |
| 8.2 | 照会の決定性 | Ledger, Allocation | `balance` |

## Components and Interfaces

| Component | Layer | Intent | Req Coverage | Key Dependencies | Contracts |
|-----------|-------|--------|--------------|------------------|-----------|
| Grants | ドメイン（純粋関数） | 入社日から付与スケジュールと年度を計算 | 2.1–2.4, 3.1, 4.4, 5.8 | なし | Service |
| Allocation | ドメイン（純粋関数） | 有効な申請を付与分に充当 | 3.2, 3.3, 4.1–4.3, 5.7, 7.7, 8.2 | Grants (P0) | Service |
| Ledger | ファサード（状態保持） | 公開API・検証・状態遷移 | 1.x, 4.x, 5.x, 6.x, 7.x, 8.x | Grants (P0), Allocation (P0) | Service, State |

### Grants（`src/leave2/grants.py`）

**Responsibilities & Constraints**
- 付与表 `GRANT_TABLE = (10, 11, 12, 14, 16, 18, 20)`。k回目（0始まり）の付与日 = 入社日 + (6 + 12k) か月。k ≥ 6 は20日
- 失効日（この日から使えない）= 付与日 + 24か月
- 月の加算はすべて `add_months` を通し、存在しない日は月末に丸める（2.3）。k回目の付与日は常に入社日から直接計算し、前回の付与日からは積み上げない（丸めの累積を防ぐ）

**Contracts**: Service [x]
```python
@dataclass(frozen=True)
class Grant:
    index: int        # 0 始まりの付与回数
    granted_on: date  # 付与日（この日から有効）
    expires_on: date  # 失効日（この日から無効）
    halves: int       # 付与量（半日単位。10日 = 20）

def add_months(d: date, months: int) -> date: ...
def grant_schedule(hired: date, through: date) -> list[Grant]:
    """granted_on <= through の付与を付与日の昇順で返す。"""
def period_of(hired: date, day: date) -> tuple[date, date] | None:
    """day を含む年度 [付与日, 次の付与日) を返す。最初の付与日より前なら None。"""
```

### Allocation（`src/leave2/allocation.py`）

**Responsibilities & Constraints**
- 入力：付与のリストと、有効な申請の（休暇日、半日数、並び順キー）のリスト
- 処理：申請を（休暇日、受付順）で並べ、各申請について「付与日 ≦ 休暇日 < 失効日」を満たす付与のうち失効日の早い順に、残量から必要量を割り当てる（1日の申請が2つの付与にまたがってもよい）
- 出力：付与ごとの残量。どれかの申請が割り当てきれない場合は「不足」を返す（例外ではなく戻り値で返す）

**Contracts**: Service [x]
```python
@dataclass(frozen=True)
class Demand:
    day: date
    halves: int     # 1 または 2
    seq: int        # 受付順

def allocate(grants: Sequence[Grant], demands: Sequence[Demand]) -> dict[int, int] | None:
    """付与 index -> 残量（半日単位）。割り当てきれなければ None。"""
```
- Invariants：残量は 0 以上、付与量以下

### Ledger（`src/leave2/ledger.py`）

**Responsibilities & Constraints**
- 状態：`employees: dict[str, date]`（社員ID → 入社日）、`requests: dict[str, LeaveRequest]`、受付順カウンタ
- `LeaveRequest`：`rid: str`, `employee_id: str`, `day: date`, `halves: int`, `status: Literal["pending","approved","cancelled"]`, `seq: int`
- 申請番号は `"R"` + 連番（例 `"R1"`）。呼び出し側は中身に依存しない

**Contracts**: Service [x] / State [x]
```python
class LeaveError(Exception): ...

class Ledger:
    def add_employee(self, employee_id: str, hired: date) -> None
    def balance(self, employee_id: str, on: date) -> float
    def apply(self, employee_id: str, day: date, unit: str, today: date) -> str
    def approve(self, rid: str) -> None
    def cancel(self, rid: str, by: str, today: date) -> None
```

| 操作 | 事前条件（満たさなければ `LeaveError`） | 事後条件 |
|------|----------------------------------------|----------|
| add_employee | IDが未登録（1.2） | 従業員を追加 |
| balance | IDが登録済み（1.3） | 状態は不変。`on` に有効な付与の残量合計 / 2 を返す。付与前なら 0.0（4.4） |
| apply | IDが登録済み（1.3）、unit ∈ {day, half}（5.3）、day ≧ today（5.4）、day ≧ 入社日（5.5）、同日の有効申請との合計 ≦ 2半日（5.6）、half なら年度内の有効な半日申請 < 10（5.8）、新しい申請を加えても `allocate` が None にならない（5.7） | pending の申請を1件追加し、rid を返す |
| approve | rid が存在（6.3）、status = pending（6.2） | approved |
| cancel | by ∈ {employee, manager}、rid が存在（7.6）、status ≠ cancelled（7.5）、today ≦ day（7.4）、by=employee なら status = pending（7.2） | cancelled |

- `balance` の計算：`grant_schedule(hired, max(on, その社員の有効申請の最遅休暇日))` で付与を求め、その社員の有効な申請全件で `allocate` し、`granted_on ≦ on < expires_on` の付与の残量を合計する（4.1, 4.2, 4.3, 7.7）
- 検証は state を変更せずに行い、すべて通ったときだけ dict への追加1回、または status の代入1回で反映する（8.1）

## Data Models
- 集約：従業員ごとの申請集合。充当の計算は社員単位で閉じる
- 不変条件：ある社員の有効な申請の集合は、常に `allocate` で割り当て可能である（申請時に保証される。取消・承認は割り当て可能性を損なわない）

## Error Handling
- 業務上できない操作はすべて `LeaveError(message)` を送出する。メッセージは日本語で理由を示す（例：「残日数が不足しています」）
- 型が誤った引数（`date` 以外など）は対象外（呼び出し側の責任）

## Testing Strategy
- **Unit（test_grants.py）**：2024-04-01入社の付与日と日数（10→11→…→20、7回目以降20）、8/31入社の付与日が2/28（うるう年は2/29）、失効日が付与日+2年、`period_of` の境界（付与日当日、次の付与日の前日、最初の付与日の前）
- **Unit（test_allocation.py）**：古い付与から先に消化、休暇日にまだ付与されていない分は使わない、失効済みの付与は使わない、1日申請が2つの付与にまたがる、不足時に None
- **受入（test_ledger.py）**：要件ごとに1つ以上のテストを置く。重点は以下
  - 残日数：付与前0、付与日当日に10、失効日の前日・当日、繰越（2回目付与後の残日数=前回残+11）、承認待ちも控除、照会日より後の申請の控除
  - 申請：過去日の拒否・当日は可、入社前の拒否、半日+半日は可、1日+半日の拒否、残日数ちょうどは可・0.5超過は拒否、まだ付与されていない分の拒否、半日11回目の拒否と次の年度での可、取消後は回数から外れること
  - 承認・取消：状態遷移表の全セル（従業員×承認済み、取消日 > 休暇日、当日は可、二重取消、不明rid、不正な by）、取消による残日数の回復と、失効済みの付与へは戻らないこと
  - 状態不変：各エラーケースの前後で残日数と申請状態が一致すること
