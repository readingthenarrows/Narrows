"""This week's traffic forecasts (Hormuz, Suez, Bab el-Mandeb in transits; Cape share in points).

Same model and rules as traffic_backtest.py (action 1.15), applied to the latest complete
ISO week: the ordinal logit learns only from weeks whose outcome was known at that date.
Model v0.2. Before Thursday 17 Dec 2026 every forecast is a trial; from then on the Thursday
forecasts are locked in data/model/forecast_log.csv (narrows/model/record.py).

Usage: python scripts/traffic_week.py -> data/model/traffic_week.csv
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import traffic_backtest as T  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from narrows.model import record  # noqa: E402

E = T.E
TARGETS = {"hormuz": False, "suez": False, "bab": False, "cape_share": True}


def forecast() -> pd.DataFrame:
    w = T.weekly()
    skill = pd.read_csv(T.OUT / "traffic_backtest_summary.csv").set_index(["target", "h"])
    covid = (w.index >= T.COVID[0]) & (w.index <= T.COVID[1])
    rows = []
    for col, share in TARGETS.items():
        X = T.features(w, col, share)
        ok = X.dropna()
        t = ok.index[-1]
        x = ok.loc[t].to_numpy(float)
        normal = T.normal(w, col)
        for h in T.HORIZONS:
            y = T.change(w[col].shift(-h), w[col], share)
            in_band = (y.index <= T.BAND_END) & ~covid
            band = round(2 * np.nanpercentile(np.abs(y[in_band].dropna()), 33)) / 2
            c = pd.Series(E.classify(y.to_numpy(), band), index=y.index).where(y.notna())
            d = X.assign(c=c).dropna(subset=list(X.columns))
            tr = d[(d.index <= t - pd.Timedelta(weeks=h)) & d["c"].notna()]
            tr = tr[~((tr.index >= T.COVID[0]) & (tr.index <= T.COVID[1]))]
            p = E.OrdinalLogit(l2=1.0).fit(tr[X.columns].to_numpy(float), tr["c"].to_numpy().astype(int)).predict(x)
            ref = E.climatology(tr["c"].to_numpy().astype(int))
            s = skill.loc[(col, h)]
            rows.append({"model": record.MODEL_VERSION, "made": dt.date.today().isoformat(), "week": t.date().isoformat(), "target": col, "h": h,
                         "target_week": (t + pd.Timedelta(weeks=h)).date().isoformat(),
                         "unit": "pt" if share else "pct", "band": band,
                         "level": round(float(w.at[t, col]), 1), "normal": round(float(normal.at[t]), 1),
                         "p_down": round(p[0], 4), "p_stable": round(p[1], 4), "p_up": round(p[2], 4),
                         "p_ref_down": round(ref[0], 4), "p_ref_stable": round(ref[1], 4), "p_ref_up": round(ref[2], 4),
                         "skill_pct": round(float(s["skill_pct"]), 1), "n_train": len(tr),
                         "status": record.status()})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    r = forecast()
    if record.is_locked(r, "traffic"):
        print("this week is already locked: the published forecasts stay as they are")
        sys.exit(0)
    r.to_csv(T.OUT / "traffic_week.csv", index=False)
    print(r.to_string(index=False))
    print(f"locked: {record.lock(r, 'traffic')} rows")
