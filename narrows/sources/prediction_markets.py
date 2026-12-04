"""Prediction-market odds on chokepoints and shipping (Polymarket, Kalshi).

Both venues expose public market data with no key. We only READ prices, to show them as
data next to Narrows' own calls: no links, no betting. One snapshot per run is appended to
data/clean/prediction_markets.csv so the history of each market's odds builds up over time.
"""
from __future__ import annotations

import json
import re

import pandas as pd

from ..common import CLEAN, get, log, merge_csv, now_utc, session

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
    merge_csv(df, CLEAN / "prediction_markets.csv", ["taken_at", "venue", "market_id", "outcome"])
    log.info("Prediction markets: %d rows (%s)", len(df), ", ".join(df["venue"].unique()))
    return df
