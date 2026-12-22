"""Normal traffic and alerts per strait, from IMF PortWatch daily transits.

Normal  = for each ISO week of the year, the mean of the 7-day average transits in that week
          in 2019 and in 2023 (Jan-Oct only: the Red Sea crisis starts in Nov 2023).
          2020-2022 are left out (Covid, congestion).
Usual variation (sigma) = week-to-week noise in the reference years: standard deviation of each
          week's gap to its own year's 9-week centred mean, in %.
Draft v0, to be validated (action 1.3): 2019 and 2023 sit at different levels, so weeks 44-52
(2019 only) give a low normal; structural growth (Malacca) also shows as an alert.
Alert   = green if |gap| <= 2 sigma, orange if 2-3 sigma, red beyond 3 sigma.

Writes data/clean/alerts.csv (one row per strait and week since 2019)
and data/clean/alerts_latest.json (latest complete week, read by the site).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from .common import CLEAN, log

REF_YEARS = (2019, 2023)
REF_2023_LAST_WEEK = 43  # end of October 2023
ORANGE, RED = 2.0, 3.0

STRAITS = {
    "Suez Canal": "suez",
    "Bab el-Mandeb Strait": "bab_el_mandeb",
    "Cape of Good Hope": "cape",
    "Malacca Strait": "malacca",
    "Strait of Hormuz": "hormuz",
    "Gibraltar Strait": "gibraltar",
}


def _weekly(df: pd.DataFrame) -> pd.DataFrame:
    df = df[df["strait"].isin(STRAITS)].copy()
    df["date"] = pd.to_datetime(df["date"])
    df["n_total"] = pd.to_numeric(df["n_total"], errors="coerce")
    df["n_container"] = pd.to_numeric(df["n_container"], errors="coerce")
    iso = df["date"].dt.isocalendar()
    df["iso_year"], df["iso_week"] = iso["year"].astype(int), iso["week"].astype(int)
    g = df.groupby(["strait", "iso_year", "iso_week"])
    w = g.agg(week_end=("date", "max"), days=("date", "nunique"),
              n_total=("n_total", "mean"), n_container=("n_container", "mean")).reset_index()
    return w[w["days"] == 7].drop(columns="days")  # complete weeks only


def build() -> pd.DataFrame:
    raw = pd.read_csv(CLEAN / "portwatch_straits.csv", dtype=str)
    w = _weekly(raw)
    # Week 53 (2020, 2026) keeps its number. The reference years have none: it borrows the normal of week 52.
    w["_ref_week"] = w["iso_week"].clip(upper=52)

    ref = w[(w["iso_year"] == 2019) | ((w["iso_year"] == 2023) & (w["iso_week"] <= REF_2023_LAST_WEEK))]
    normal = ref.groupby(["strait", "iso_week"])["n_total"].mean().rename("normal").rename_axis(["strait", "_ref_week"]).reset_index()
    out = w.merge(normal, on=["strait", "_ref_week"], how="left")
    out["gap_pct"] = (out["n_total"] / out["normal"] - 1) * 100

    is_ref = (out["iso_year"] == 2019) | ((out["iso_year"] == 2023) & (out["iso_week"] <= REF_2023_LAST_WEEK))
    # usual week-to-week noise: gap of each reference week to its own year's 9-week centred mean
    out = out.sort_values(["strait", "iso_year", "iso_week"])
    roll = out.groupby(["strait", "iso_year"])["n_total"].transform(lambda s: s.rolling(9, center=True, min_periods=5).mean())
    out["_noise"] = (out["n_total"] / roll - 1) * 100
    sigma = out[is_ref.reindex(out.index)].groupby("strait")["_noise"].std().rename("sigma_pct")
    out = out.drop(columns="_noise")
    out = out.join(sigma, on="strait")
    z = out["gap_pct"].abs() / out["sigma_pct"]
    out["level"] = np.select([z > RED, z > ORANGE], ["red", "orange"], default="green")
    out["key"] = out["strait"].map(STRAITS)

    out = out.sort_values(["strait", "week_end"])
    out["gap_prev_week_pct"] = out.groupby("strait")["n_total"].pct_change() * 100
    year_ago = out[out["iso_week"] <= 52].set_index(["strait", "iso_year", "iso_week"])["n_total"]
    before = year_ago.reindex(pd.MultiIndex.from_arrays([out["strait"], out["iso_year"] - 1, out["_ref_week"]])).to_numpy()
    out["gap_prev_year_pct"] = (out["n_total"] / before - 1) * 100

    cols = ["week_end", "iso_year", "iso_week", "key", "strait", "n_total", "n_container", "normal",
            "gap_pct", "sigma_pct", "level", "gap_prev_week_pct", "gap_prev_year_pct"]
    out = out[cols].copy()
    out["week_end"] = out["week_end"].dt.strftime("%Y-%m-%d")
    num = ["n_total", "n_container", "normal", "gap_pct", "sigma_pct", "gap_prev_week_pct", "gap_prev_year_pct"]
    out[num] = out[num].round(1)
    out.to_csv(CLEAN / "alerts.csv", index=False)

    latest = out.loc[out.groupby("key")["week_end"].idxmax()]
    payload = {
        "method": "Normal = mean of the same ISO week in 2019 and Jan-Oct 2023. "
                  "Orange beyond 2 usual variations, red beyond 3.",
        "source": "IMF PortWatch (UN Global Platform AIS data)",
        "straits": latest.replace({np.nan: None}).to_dict(orient="records"),
    }
    (CLEAN / "alerts_latest.json").write_text(json.dumps(payload, indent=1, ensure_ascii=False))
    log.info("Alerts: %d rows, latest week %s", len(out), latest["week_end"].max())
    return out
