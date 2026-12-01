"""充当計算：有効な申請を付与分に割り当て、付与ごとの残量を求める（grants にのみ依存）。"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from leave2.grants import Grant


@dataclass(frozen=True)
class Demand:
    day: date    # 休暇日
    halves: int  # 1（半日）または 2（1日）
    seq: int     # 受付順


def allocate(grants: Sequence[Grant], demands: Sequence[Demand]) -> dict[int, int] | None:
    """付与 index -> 残量（半日単位）を返す。割り当てきれない申請があれば None。

    申請を休暇日順（同日は受付順）に処理し、各休暇日に有効な付与
    （付与日 <= 休暇日 < 失効日）のうち失効の早いものから割り当てる。
    """
    remaining = {g.index: g.halves for g in grants}
    by_expiry = sorted(grants, key=lambda g: (g.expires_on, g.index))
    for demand in sorted(demands, key=lambda x: (x.day, x.seq)):
        need = demand.halves
        for g in by_expiry:
            if need == 0:
                break
            if not (g.granted_on <= demand.day < g.expires_on):
                continue
            take = min(need, remaining[g.index])
            remaining[g.index] -= take
            need -= take
        if need > 0:
            return None
    return remaining
