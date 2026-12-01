# プロジェクト構成

## 構成方針

小さなドメインライブラリ。`src/` レイアウトでパッケージを置き、テストは `tests/` に分ける。

## ディレクトリパターン

### パッケージ
**場所**: `src/leave2/`
**目的**: 有給休暇ドメインのコード。公開入口は `src/leave2/ledger.py`（`Ledger`, `LeaveError`）
**例**: 付与日数計算などの純粋関数は入口モジュールから分けてもよいが、公開APIは `leave2.ledger` から import できること

### テスト
**場所**: `tests/`
**目的**: pytest テスト。ファイル名は `test_*.py`

## 命名規則

- **ファイル/モジュール**: snake_case
- **クラス**: PascalCase
- **関数・メソッド**: snake_case

## import

```python
from leave2.ledger import Ledger, LeaveError  # 公開API
```

## コード構成の原則

- 公開APIは薄く、業務ルール（付与・期限・消化順・取消可否）は読みやすい単位に分ける
- 状態変更は検証完了後にまとめて行う

---
_ファイル一覧ではなくパターンを記す_
