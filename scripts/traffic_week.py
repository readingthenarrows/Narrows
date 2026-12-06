"""This week's traffic forecasts (Hormuz, Suez, Bab el-Mandeb in transits; Cape share in points).

Same model and rules as traffic_backtest.py (action 1.15), applied to the latest complete
ISO week: the ordinal logit learns only from weeks whose outcome was known at that date.
Before 1 January 2027 every forecast is a trial ("essai").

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

E = T.E
OFFICIAL_FROM = dt.date(2027, 1, 1)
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
            s = skill.loc[(col, h)]
            rows.append({"made": dt.date.today().isoformat(), "week": t.date().isoformat(), "target": col, "h": h,
                         "target_week": (t + pd.Timedelta(weeks=h)).date().isoformat(),
                         "unit": "pt" if share else "pct", "band": band,
                         "level": round(float(w.at[t, col]), 1), "normal": round(float(normal.at[t]), 1),
                         "p_down": round(p[0], 4), "p_stable": round(p[1], 4), "p_up": round(p[2], 4),
                         "skill_pct": round(float(s["skill_pct"]), 1), "n_train": len(tr),
                         "status": "official" if dt.date.today() >= OFFICIAL_FROM else "trial"})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    r = forecast()
    r.to_csv(T.OUT / "traffic_week.csv", index=False)
    print(r.to_string(index=False))
