"""Action 1.15: backtest of the traffic forecasts (Hormuz, Suez, Bab el-Mandeb, Cape share).

Same rules as the WCI backtest, so the scores can be compared:
- origin = last complete ISO week (Monday-Sunday) known at the Thursday lock;
- target = change between week t and week t+h (h = 1 and 4), in % for transits and in
  percentage points for the Cape share;
- 3 classes down / stable / up; the stable band is the 33rd percentile of absolute moves,
  fixed on 2019-01 -> 2023-10 (Covid regime excluded) before looking at the test period;
- test = every week since 2024-01-01, expanding window, the model only learns from
  origins whose outcome was already known (t + h <= now);
- reference = historical class frequencies (climatology), not "always stable", as for the WCI.

Outputs: data/model/traffic_backtest_forecasts.csv, data/model/traffic_backtest_summary.csv
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from narrows.model import engines as E  # noqa: E402

CLEAN, OUT = ROOT / "data/clean", ROOT / "data/model"
CFG = json.loads((ROOT / "config/model.json").read_text())
COVID = [pd.Timestamp(d) for d in CFG["covid_regime"]]
BAND_END, TEST_START = pd.Timestamp("2023-10-31"), pd.Timestamp("2024-01-01")
HORIZONS = CFG["horizons_weeks"]
STRAITS = {"hormuz": "Strait of Hormuz", "suez": "Suez Canal", "bab": "Bab el-Mandeb Strait",
           "cape": "Cape of Good Hope"}


def weekly() -> pd.DataFrame:
    d = pd.read_csv(CLEAN / "portwatch_straits.csv", parse_dates=["date"])
    d = d[d["strait"].isin(STRAITS.values())]
    w = (d.pivot_table(index="date", columns="strait", values="n_total", aggfunc="sum")
         .rename(columns={v: k for k, v in STRAITS.items()}))
    days = w.resample("W-SUN").count().min(axis=1)
    w = w.resample("W-SUN").mean()[days == 7]          # complete weeks only
    w["cape_share"] = 100 * w["cape"] / (w["cape"] + w["suez"])
    return w


def normal(w: pd.DataFrame, col: str) -> pd.Series:
    iso = w.index.isocalendar().week.astype(int).clip(upper=52)  # no week 53 in 2019 or 2023: use week 52
    ref = w[(w.index.year.isin([2019, 2023])) & (w.index <= BAND_END)]
    by_week = ref.groupby(ref.index.isocalendar().week.astype(int))[col].mean()
    return pd.Series(iso.map(by_week).to_numpy(), index=w.index)


def change(a, b, share: bool):
    return (a - b) if share else 100 * (a / b - 1)


def features(w: pd.DataFrame, col: str, share: bool) -> pd.DataFrame:
    s, n = w[col], normal(w, col)
    f = pd.DataFrame(index=w.index)
    f["chg_1w"] = change(s, s.shift(1), share)
    f["chg_4w"] = change(s, s.shift(4), share)
    f["gap_normal"] = change(s, n, share)
    f["gap_4w_mean"] = change(s, s.rolling(4).mean(), share)
    # cross-strait signal: what happens at the other Red Sea / Gulf gates
    for other in ("hormuz", "bab", "suez"):
        if other != col:
            f[f"{other}_chg_4w"] = change(w[other], w[other].shift(4), False)
    return f


def run() -> tuple[pd.DataFrame, pd.DataFrame]:
    w = weekly()
    targets = {"hormuz": False, "suez": False, "bab": False, "cape_share": True}
    rows = []
    for col, share in targets.items():
        X = features(w, col, share)
        for h in HORIZONS:
            y = change(w[col].shift(-h), w[col], share)
            in_band = (y.index <= BAND_END) & ~((y.index >= COVID[0]) & (y.index <= COVID[1]))
            band = round(2 * np.nanpercentile(np.abs(y[in_band].dropna()), 33)) / 2
            c = pd.Series(E.classify(y.to_numpy(), band), index=y.index).where(y.notna())
            data = X.assign(y=y, c=c).dropna(subset=list(X.columns))
            covid = (data.index >= COVID[0]) & (data.index <= COVID[1])
            for t in data.index[(data.index >= TEST_START) & data["y"].notna()]:
                known = data[(data.index <= t - pd.Timedelta(weeks=h)) & ~covid[: len(data)] & data["c"].notna()]
                tr = known[known.index < t]
                ck = tr["c"].to_numpy().astype(int)
                k = int(data.at[t, "c"])
                p_ref = E.climatology(ck)
                model = E.OrdinalLogit(l2=1.0).fit(tr[X.columns].to_numpy(), ck)
                p_mod = model.predict(data.loc[t, X.columns].to_numpy(dtype=float))
                rows.append({"target": col, "h": h, "week": t.date(), "band": band, "actual": round(data.at[t, "y"], 2),
                             "class": k, "p_down": p_mod[0], "p_stable": p_mod[1], "p_up": p_mod[2],
                             "rps": E.rps(p_mod, k), "rps_no_change": E.rps(p_ref, k),
                             "hit": int(np.argmax(p_mod) == k), "hit_no_change": int(np.argmax(p_ref) == k)})
    fc = pd.DataFrame(rows)
    fc["year"] = pd.to_datetime(fc["week"]).dt.year
    summ = (fc.groupby(["target", "h"]).agg(n=("rps", "size"), band=("band", "first"), rps=("rps", "mean"),
                                           rps_no_change=("rps_no_change", "mean"), hit=("hit", "mean"),
                                           hit_no_change=("hit_no_change", "mean")).reset_index())
    summ["skill_pct"] = 100 * (1 - summ["rps"] / summ["rps_no_change"])
    yearly = (fc.groupby(["target", "h", "year"]).apply(lambda g: 100 * (1 - g["rps"].mean() / g["rps_no_change"].mean()),
                                                         include_groups=False).unstack("year").round(1))
    summ = summ.merge(yearly.add_prefix("skill_").reset_index(), on=["target", "h"]).round(4)
    fc.round(4).to_csv(OUT / "traffic_backtest_forecasts.csv", index=False)
    summ.to_csv(OUT / "traffic_backtest_summary.csv", index=False)
    return fc, summ


if __name__ == "__main__":
    _, s = run()
    print(s.to_string(index=False))
