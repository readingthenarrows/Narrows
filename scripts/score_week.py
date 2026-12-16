"""Score the locked forecasts (data/model/forecast_log.csv) whose outcome is now known.

Writes data/model/forecast_scores.csv: status (scored / not_scored), outcome class, RPS of the model and of
the baseline (historical class frequencies stored at lock time), and whether the top class was right.
No Drewry rate or move is written.

An outcome is the move between two published values, matched by date. A Drewry week that was never published
(Christmas, New Year) is interpolated in the weekly panel for the model's inputs, but never used as an
outcome: the forecast is marked not_scored.

Usage: NARROWS_PRIVATE=../narrows-data python scripts/score_week.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import traffic_backtest as T  # noqa: E402
from narrows.common import PRIVATE_MODEL  # noqa: E402
from narrows.model import record  # noqa: E402


def moves(s: pd.Series, kind: str, target: str, h: int, share: bool = False) -> pd.DataFrame:
    """Realised move of `s` (published values only, indexed by date) from each week to h weeks later."""
    s = s.dropna().sort_index()
    weeks = s.index
    goal = weeks + pd.Timedelta(weeks=h)
    later = pd.Series(s.reindex(goal).to_numpy(), index=weeks)
    return pd.DataFrame({"kind": kind, "target": target, "h": h, "week": weeks.strftime("%Y-%m-%d"),
                         "change": T.change(later, s, share).to_numpy(),
                         "missing": later.isna().to_numpy() & (goal <= weeks.max())})


def outcomes(drewry: pd.DataFrame, traffic: pd.DataFrame) -> pd.DataFrame:
    """drewry: week, route, usd_per_40ft, filled. traffic: one column per series, complete weeks only."""
    real = drewry[~drewry["filled"].astype(str).str.lower().eq("true")]
    out = []
    for target, h in record.EXPECTED["freight"]:
        s = real[real["route"] == target].set_index("week")["usd_per_40ft"]
        out.append(moves(s, "freight", target, h))
    for target, h in record.EXPECTED["traffic"]:
        out.append(moves(traffic[target], "traffic", target, h, target == "cape_share"))
    return pd.concat(out, ignore_index=True)


if __name__ == "__main__":
    s = record.score(outcomes(pd.read_csv(PRIVATE_MODEL / "drewry_weekly.csv", parse_dates=["week"]), T.weekly()))
    print(f"{(s['status'] == 'scored').sum()} forecasts scored, {(s['status'] == 'not_scored').sum()} without a usable outcome")
