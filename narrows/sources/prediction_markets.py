"""Prediction-market odds on chokepoints and shipping (Polymarket, Kalshi).

Both venues expose public market data with no key. We only READ prices, to show them as
data next to Narrows' own calls: no links, no betting.

Each run writes the full snapshot to data/clean/prediction_markets_latest.csv (what the site reads)
and appends to the monthly history data/clean/prediction_markets/YYYY-MM.csv only the outcomes whose
probability moved by at least 1 point since the last stored value, plus one full snapshot per day. This keeps every file
far below GitHub's 50 MB warning.
"""
from __future__ import annotations

import json
import re

import pandas as pd

from ..common import CLEAN, get, log, now_utc, session

HIST = CLEAN / "prediction_markets"
KEY = ["venue", "market_id", "outcome"]

KEYWORDS = re.compile(
    r"hormuz|red sea|houthi|bab[ -]el[ -]mandeb|suez|strait|shipping|tanker|container ship|panama canal",
    re.I,
)

POLY = "https://gamma-api.polymarket.com"
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"


POLY_QUERIES = ["hormuz", "red sea", "houthi", "suez", "bab el-mandeb", "panama canal", "shipping"]
KALSHI_SERIES = ["KXHORMUZNORM"]  # always read, even if the series listing misses it


def _poly() -> list[dict]:
    """Search the public endpoint per keyword (the full /events listing is too long to page)."""
    sess, rows, seen = session(), [], set()
    for q in POLY_QUERIES:
        events = get(f"{POLY}/public-search", params={"q": q, "limit_per_type": 50}, sess=sess).json().get("events") or []
        for ev in events:
            title = ev.get("title") or ""
            if ev.get("closed") or ev.get("id") in seen or not KEYWORDS.search(title):
                continue
            seen.add(ev.get("id"))
            for m in ev.get("markets") or []:
                if m.get("closed"):
                    continue
                try:
                    outcomes = json.loads(m.get("outcomes") or "[]")
                    prices = [float(p) for p in json.loads(m.get("outcomePrices") or "[]")]
                except (ValueError, TypeError):
                    continue
                for o, p in zip(outcomes, prices):
                    rows.append({
                        "venue": "polymarket", "event": title, "market_id": str(m.get("id")),
                        "question": m.get("question") or title, "outcome": o, "probability": round(p, 4),
                        "volume_usd": m.get("volume"), "close_time": m.get("endDate"),
                        "source_url": f"https://polymarket.com/event/{ev.get('slug', '')}",
                    })
    return rows


def _kalshi() -> list[dict]:
    sess, rows = session(), []
    series = get(f"{KALSHI}/series", sess=sess).json().get("series", [])
    wanted = list(dict.fromkeys(KALSHI_SERIES + [s["ticker"] for s in series if KEYWORDS.search(s.get("title") or "")]))
    for ticker in wanted:
        markets = get(f"{KALSHI}/markets", params={"series_ticker": ticker, "status": "open", "limit": 200},
                      sess=sess).json().get("markets", [])
        for m in markets:
            # Kalshi now quotes prices as dollar strings between 0 and 1 (yes_bid_dollars...)
            def num(k):
                v = m.get(k)
                try:
                    return float(v) if v not in (None, "") else None
                except ValueError:
                    return None
            bid, ask, last = num("yes_bid_dollars"), num("yes_ask_dollars"), num("last_price_dollars")
            mid = (bid + ask) / 2 if bid is not None and ask and ask > 0 else last
            if mid is None:
                continue
            rows.append({
                "venue": "kalshi", "event": m.get("event_ticker"), "market_id": m.get("ticker"),
                "question": m.get("title") or m.get("subtitle"), "outcome": m.get("yes_sub_title") or "Yes",
                "probability": round(mid, 4), "volume_usd": m.get("volume_fp") or m.get("volume"),
                "close_time": m.get("close_time"), "source_url": f"https://kalshi.com/markets/{ticker.lower()}",
            })
    return rows


def snapshot() -> pd.DataFrame:
    errors, rows = [], []
    for name, fn in (("polymarket", _poly), ("kalshi", _kalshi)):
        try:
            rows += fn()
        except Exception as e:  # one venue down must not block the other
            errors.append(f"{name}: {e}")
            log.warning("Prediction markets, %s failed: %s", name, e)
    if not rows:
        raise RuntimeError("no prediction-market rows" + (f" ({'; '.join(errors)})" if errors else ""))
    df = pd.DataFrame(rows)
    df.insert(0, "taken_at", now_utc())
    df.to_csv(CLEAN / "prediction_markets_latest.csv", index=False)
    append_history(df)
    log.info("Prediction markets: %d rows (%s)", len(df), ", ".join(df["venue"].unique()))
    return df


def _last_known() -> pd.DataFrame:
    """Last stored probability per outcome, from the two most recent monthly files."""
    files = sorted(HIST.glob("*.csv"))[-2:]
    if not files:
        return pd.DataFrame(columns=KEY + ["probability", "taken_at"])
    h = pd.concat([pd.read_csv(f, dtype=str) for f in files], ignore_index=True)
    return h.sort_values("taken_at").drop_duplicates(KEY, keep="last")[KEY + ["probability", "taken_at"]]


def append_history(df: pd.DataFrame) -> int:
    """Append changed outcomes (and a full snapshot on the first run of each UTC day) to the monthly file."""
    HIST.mkdir(parents=True, exist_ok=True)
    df = df.astype(str)
    last = _last_known()
    day = df["taken_at"].iloc[0][:10]
    first_today = last.empty or not (last["taken_at"].str[:10] == day).any()
    if first_today:
        keep = df
    else:
        m = df.merge(last, on=KEY, how="left", suffixes=("", "_prev"))
        p, q = pd.to_numeric(m["probability"], errors="coerce"), pd.to_numeric(m["probability_prev"], errors="coerce")
        keep = df[(q.isna() | ((p - q).abs() >= 0.01)).to_numpy()]   # new outcome, or moved by 1 point or more
    if keep.empty:
        return 0
    path = HIST / f"{day[:7]}.csv"
    keep.to_csv(path, mode="a", header=not path.exists(), index=False)
    return len(keep)
