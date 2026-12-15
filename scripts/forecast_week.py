"""This week's forecasts from the champion model (WCI Rotterdam and Genoa, 1 and 4 weeks).

Same models, inputs and settings as champion_report.py, but for the latest week whose inputs
are known: training uses only weeks whose outcome was known on that Thursday.
Model v0.2. Before Thursday 17 Dec 2026 every forecast is a trial; from then on the Thursday
forecasts are locked in data/model/forecast_log.csv (narrows/model/record.py).

Usage: NARROWS_PRIVATE=../narrows-data python scripts/forecast_week.py -> data/model/forecasts_week.csv
"""
from __future__ import annotations

import datetime as dt
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor, RandomForestClassifier
from sklearn.linear_model import QuantileRegressor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from champion_report import inputs  # noqa: E402
from narrows.common import DATA  # noqa: E402
from narrows.model import engines as E  # noqa: E402
from narrows.model import record  # noqa: E402
from narrows.model.features import build, load_config  # noqa: E402

warnings.filterwarnings("ignore")
TARGETS = ["shanghai_rotterdam", "shanghai_genoa"]


def forecast(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    rows = []
    for target in TARGETS:
        g = df[df["target"] == target].sort_values("week").reset_index(drop=True)
        cols = inputs(target, "with EC")
        now = g.dropna(subset=cols).iloc[-1]
        t = now["week"]
        x = now[cols].to_numpy(float)
        for h in cfg["horizons_weeks"]:
            band = cfg["stability_band_pct"][target][str(h)]
            ycol = f"y_{h}w"
            tr = g[(g["week"] + pd.Timedelta(weeks=h) <= t) & g[ycol].notna()].dropna(subset=cols)
            X, y = tr[cols].to_numpy(float), tr[ycol].to_numpy(float)
            c = E.classify(y, band)
            p1 = E.OrdinalLogit(l2=10).fit(X, c).predict(x)
            b = HistGradientBoostingClassifier(max_depth=2, learning_rate=0.05, max_iter=150, l2_regularization=1.0, min_samples_leaf=10).fit(X, c)
            f = RandomForestClassifier(n_estimators=150, min_samples_leaf=8, max_features="sqrt", random_state=0, n_jobs=2).fit(X, c)

            def pp(m):
                p = np.zeros(3); p[m.classes_.astype(int)] = m.predict_proba(x.reshape(1, -1))[0]
                return p
            p = (p1 + pp(b) + pp(f)) / 3
            ref = E.climatology(c)
            hq = [HistGradientBoostingRegressor(loss="quantile", quantile=a, max_depth=2, learning_rate=0.05, max_iter=150, min_samples_leaf=10).fit(X, y) for a in E.QUANTILES]
            mu, sd = X.mean(0), X.std(0) + 1e-9
            qr = [QuantileRegressor(quantile=a, alpha=0.05, solver="highs").fit((X - mu) / sd, y) for a in E.QUANTILES]
            q = (E.knn_quantiles(X, y, x, k=40) + np.sort([m.predict(x.reshape(1, -1))[0] for m in hq])
                 + np.sort([m.predict(((x - mu) / sd).reshape(1, -1))[0] for m in qr])) / 3
            rows.append({"model": record.MODEL_VERSION, "made": dt.date.today().isoformat(), "week": t.date().isoformat(), "target": target, "h": h,
                         "target_week": (t + pd.Timedelta(weeks=h)).date().isoformat(), "band_pct": band,
                         "p_down": round(p[0], 4), "p_stable": round(p[1], 4), "p_up": round(p[2], 4),
                         "p_ref_down": round(ref[0], 4), "p_ref_stable": round(ref[1], 4), "p_ref_up": round(ref[2], 4),
                         "q10": round(q[0], 2), "q50": round(q[1], 2), "q90": round(q[2], 2), "n_train": len(tr),
                         "status": record.status()})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    cfg = load_config()
    df = build()
    df = df[~df["covid"]].copy()
    r = forecast(df, cfg)
    if record.is_locked(r, "freight"):
        print("this week is already locked: the published forecasts stay as they are")
        sys.exit(0)
    r.to_csv(DATA / "model" / "forecasts_week.csv", index=False)
    print(r.to_string(index=False))
    print(f"locked: {record.lock(r, 'freight')} rows")
