"""Official forecast record: the model version, the lock, and the public score.

Every Thursday the forecasts of the current version are appended to data/model/forecast_log.csv.
A row is written once and never changed: a later run of the same week is ignored. Scores go to
data/model/forecast_scores.csv once the outcome is known. Neither file holds a Drewry rate:
only probabilities, the outcome class (down / stable / up) and the scores.

Version history: CHANGELOG.md. v0.1 (freight only, tested on past data) is frozen in
data/model/archive/v0.1/. v0.2 is the first version scored live.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

from ..common import DATA, now_utc
from . import engines as E

MODEL_VERSION = "v0.2"
OFFICIAL_FROM = dt.date(2026, 12, 17)  # first locked forecast, Thursday 17 Dec 2026
LOCK_DAYS = (3, 4)  # Thursday, or Friday if GitHub skipped the Thursday run (locked_at says when)
LOG = DATA / "model" / "forecast_log.csv"
SCORES = DATA / "model" / "forecast_scores.csv"
KEY = ["model", "kind", "target", "h", "week"]
COLS = KEY + ["target_week", "band", "p_down", "p_stable", "p_up",
              "p_ref_down", "p_ref_stable", "p_ref_up", "n_train", "made", "locked_at"]


def status(today: dt.date | None = None) -> str:
    return "official" if (today or dt.date.today()) >= OFFICIAL_FROM else "trial"


def is_locked(rows: pd.DataFrame, kind: str, path: Path = LOG) -> bool:
    """True if this week's forecasts are already in the log: a later run must not replace them."""
    if not path.exists() or rows.empty:
        return False
    old = pd.read_csv(path, dtype=str)
    return bool(((old["model"] == MODEL_VERSION) & (old["kind"] == kind)
                 & (old["week"].isin(rows["week"].astype(str)))).any())


def lock(rows: pd.DataFrame, kind: str, today: dt.date | None = None, path: Path = LOG) -> int:
    """Append this week's official forecasts to the log. Returns the number of rows written.

    kind: 'freight' (week = the Thursday of the Drewry release) or 'traffic' (week = last complete
    PortWatch week). Freight rows are locked only if they use this Thursday's Drewry value.
    """
    today = today or dt.date.today()
    if status(today) != "official" or today.weekday() not in LOCK_DAYS or rows.empty:
        return 0
    r = rows.copy()
    if kind == "freight":
        thursday = today - dt.timedelta(days=today.weekday() - 3)
        r = r[r["week"] == thursday.isoformat()]
        if r.empty:
            return 0
    r["kind"] = kind
    r["band"] = r["band_pct"] if "band_pct" in r else r["band"]
    r["locked_at"] = now_utc()
    r = r[COLS].astype(str)
    old = pd.read_csv(path, dtype=str) if path.exists() else pd.DataFrame(columns=COLS)
    have = set(map(tuple, old[KEY].to_numpy()))
    new = r[[tuple(k) not in have for k in r[KEY].to_numpy()]]
    if new.empty:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.concat([old, new], ignore_index=True).to_csv(path, index=False)
    return len(new)


def score(outcomes: pd.DataFrame, path: Path = LOG, out: Path = SCORES) -> pd.DataFrame:
    """Score every logged forecast whose outcome is known.

    outcomes: columns kind, target, h, week, change (the realised move, % or points). Only the
    class is written out, never the move itself (Drewry moves stay private).
    """
    if not path.exists():
        return pd.DataFrame()
    log = pd.read_csv(path, dtype={"week": str})
    o = outcomes.assign(week=outcomes["week"].astype(str))
    m = log.merge(o, on=["kind", "target", "h", "week"], how="inner").dropna(subset=["change"])
    rows = []
    for _, r in m.iterrows():
        k = int(E.classify(np.array([r["change"]]), float(r["band"]))[0])
        p = r[["p_down", "p_stable", "p_up"]].to_numpy(float)
        ref = r[["p_ref_down", "p_ref_stable", "p_ref_up"]].to_numpy(float)
        rows.append({**{c: r[c] for c in KEY}, "target_week": r["target_week"], "outcome": ["down", "stable", "up"][k],
                     "rps": round(E.rps(p, k), 4), "rps_no_change": round(E.rps(ref, k), 4),
                     "hit": int(np.argmax(p) == k)})
    s = pd.DataFrame(rows, columns=KEY + ["target_week", "outcome", "rps", "rps_no_change", "hit"])
    s.to_csv(out, index=False)
    return s
