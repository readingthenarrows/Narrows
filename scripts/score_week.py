"""Score the locked forecasts (data/model/forecast_log.csv) whose outcome is now known.

Writes data/model/forecast_scores.csv: outcome class, RPS of the model and of the "nothing changes"
reference (historical class frequencies stored at lock time), and whether the top class was right.
No Drewry rate or move is written.

Usage: NARROWS_PRIVATE=../narrows-data python scripts/score_week.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import traffic_backtest as T  # noqa: E402
from narrows.model import record  # noqa: E402
from narrows.model.features import build, load_config  # noqa: E402


def outcomes() -> pd.DataFrame:
    cfg = load_config()
    out = []
    df = build()
    for h in cfg["horizons_weeks"]:
        g = df[["target", "week", f"y_{h}w"]].rename(columns={f"y_{h}w": "change"})
        out.append(g.assign(kind="freight", h=h, week=g["week"].dt.date.astype(str)))
    w = T.weekly()
    for col in ["hormuz", "suez", "bab", "cape_share"]:
        for h in T.HORIZONS:
            ch = T.change(w[col].shift(-h), w[col], col == "cape_share")
            out.append(pd.DataFrame({"kind": "traffic", "target": col, "h": h,
                                     "week": ch.index.date.astype(str), "change": ch.to_numpy()}))
    return pd.concat(out, ignore_index=True)


if __name__ == "__main__":
    s = record.score(outcomes())
    print(f"{len(s)} forecasts scored")
