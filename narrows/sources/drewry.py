"""Drewry World Container Index: the composite and its 8 East-West routes.

Forecast routes: Shanghai -> Rotterdam, Shanghai -> Genoa (Los Angeles is the control). The composite and the
other routes (backhauls, New York, transatlantic) are context for the dashboard.

Published every Thursday at drewry.co.uk. Three ways in, tried in order:
  1. akshare.drewry_wci_index (reads the Infogram chart behind Drewry's page, multi-year weekly history)
  2. the Drewry page text for the current week ("Shanghai–Rotterdam ... to $X,XXX per 40ft")
  3. press reprints of Drewry's weekly release, checked against 1 and 2 (see drewry_press.py)
Unit: USD per 40ft container, spot.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

import pandas as pd

from ..common import HISTORY_START, PRIVATE_CLEAN, get, log, merge_csv

PAGE = "https://www.drewry.co.uk/supply-chain-advisors/supply-chain-expertise/world-container-index-assessed-by-drewry"
ROUTES = {
    "shanghai_rotterdam": {"akshare": "shanghai-rotterdam", "pattern": r"Shanghai\s*(?:–|-|to)\s*Rotterdam"},
    "shanghai_genoa": {"akshare": "shanghai-genoa", "pattern": r"Shanghai\s*(?:–|-|to)\s*Genoa"},
    "shanghai_los_angeles": {"akshare": "shanghai-los angeles", "pattern": r"Shanghai\s*(?:–|-|to)\s*Los Angeles"},
}
# context series: akshare only (the weekly page text is parsed for the three core routes)
EXTRA = {
    "composite": "composite",
    "rotterdam_shanghai": "rotterdam-shanghai",
    "los_angeles_shanghai": "los angeles-shanghai",
    "shanghai_new_york": "shanghai-new york",
    "new_york_rotterdam": "new york-rotterdam",
    "rotterdam_new_york": "rotterdam-new york",
}
OUT = PRIVATE_CLEAN / "drewry_wci.csv"
KEYS = ["date", "route"]
# Values where Drewry's chart contradicts Drewry's own weekly release (typos, a frozen week).
# Kept in the private repository with the old value, the new one and the release URL.
CORRECTIONS = PRIVATE_CLEAN / "drewry_corrections.csv"


def apply_corrections() -> int:
    """Overwrite chart values listed in drewry_corrections.csv. Run after every merge, since the
    chart is read again each day and would bring the wrong values back."""
    if not CORRECTIONS.exists() or not OUT.exists():
        return 0
    fix = pd.read_csv(CORRECTIONS, dtype=str)
    wci = pd.read_csv(OUT, dtype=str)
    key = wci["date"] + "|" + wci["route"]
    new = dict(zip(fix["date"] + "|" + fix["route"], fix["usd_per_40ft"]))
    hit = key.isin(new)
    wci.loc[hit, "usd_per_40ft"] = key[hit].map(new)
    wci.loc[hit, "source"] = "correction:drewry_release"
    wci.to_csv(OUT, index=False)
    return int(hit.sum())


def from_akshare() -> pd.DataFrame:
    import akshare as ak

    # akshare renamed drewry_wci_index to index_wci_drewry in 1.20.45; keep both so a pinned or newer
    # version both work
    wci = getattr(ak, "index_wci_drewry", None) or ak.drewry_wci_index

    def one(route: str, symbol: str) -> pd.DataFrame:
        df = wci(symbol=symbol)
        df = df.rename(columns={df.columns[0]: "date", df.columns[1]: "usd_per_40ft"})
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        df["route"] = route
        df["source"] = "drewry_infogram"
        return df[["date", "route", "usd_per_40ft", "source"]]

    frames = [one(route, cfg["akshare"]) for route, cfg in ROUTES.items()]
    for route, symbol in EXTRA.items():
        try:
            frames.append(one(route, symbol))
        except Exception as e:  # context only: never fail the run for these
            log.warning("Drewry %s not available: %s", route, e)
    return pd.concat(frames, ignore_index=True)


VALUE_RE = r"[^$]{0,120}?(?:to|at)\s*(?:US)?\$\s?([\d,]{3,6})\s*per\s*40\s?ft"


# patterns for the context series in the weekly release text, so the daily run keeps them current
PAGE_EXTRA = {
    "composite": r"(?:WCI|World Container Index)\)?\s*composite",
    "rotterdam_shanghai": r"Rotterdam\s*(?:–|-|to)\s*Shanghai",
    "los_angeles_shanghai": r"Los Angeles\s*(?:–|-|to)\s*Shanghai",
    "shanghai_new_york": r"Shanghai\s*(?:–|-|to)\s*New York",
    "new_york_rotterdam": r"New York\s*(?:–|-|to)\s*Rotterdam",
    "rotterdam_new_york": r"Rotterdam\s*(?:–|-|to)\s*New York",
}


def parse_release(text: str) -> dict[str, int]:
    """Extract route values from one weekly Drewry release text (Drewry page or a press reprint)."""
    text = re.sub(r"\s+", " ", text)
    found = {}
    for route, pattern in PAGE_EXTRA.items():
        m = re.search(pattern + VALUE_RE, text, flags=re.I)
        if m:
            found[route] = int(m.group(1).replace(",", ""))
    for route, cfg in ROUTES.items():
        m = re.search(cfg["pattern"] + VALUE_RE, text, flags=re.I)
        if m:
            found[route] = int(m.group(1).replace(",", ""))
    return found


def parse_release_date(text: str) -> str | None:
    m = re.search(r"assessment for Thursday,?\s*(\d{1,2})\s+([A-Za-z]{3,9})\.?\s+(\d{4})", text)
    if not m:
        return None
    return pd.to_datetime(f"{m.group(1)} {m.group(2)} {m.group(3)}", dayfirst=True).strftime("%Y-%m-%d")


def from_page() -> pd.DataFrame:
    from bs4 import BeautifulSoup

    html = get(PAGE).text
    text = BeautifulSoup(html, "lxml").get_text(" ")
    from .drewry_press import parse_date, parse_release as parse_press

    d = parse_release_date(text) or parse_date(text)
    vals = {v["route"]: v["value"] for v in parse_press(text) if v["kind"] == "direct"} or parse_release(text)
    if not d or not vals:
        raise RuntimeError("Could not parse the Drewry page this week")
    return pd.DataFrame([{"date": d, "route": r, "usd_per_40ft": v, "source": "drewry_page"} for r, v in vals.items()])


def _have_this_week(today: date | None = None) -> bool:
    """True once the latest Drewry Thursday is stored for the three core routes. Drewry publishes on
    Thursday, so from then until the next Thursday there is nothing new to read: one request a week
    instead of one per run, which keeps us clear of the page's rate limit (HTTP 429)."""
    today = today or date.today()
    thursday = today - timedelta(days=(today.weekday() - 3) % 7)
    if not OUT.exists():
        return False
    wci = pd.read_csv(OUT, dtype=str)
    have = set(wci.loc[wci["date"] == thursday.isoformat(), "route"])
    return set(ROUTES) <= have


def fetch() -> pd.DataFrame:
    """Chart history (akshare) and this week's page text; both are merged, the newest value wins.

    The chart can lag the page by several weeks, so the page is always read too.
    """
    errors, got = [], []
    if _have_this_week():
        log.info("Drewry: this week's values are already stored, the page is not read again")
        return pd.DataFrame(columns=["date", "route", "usd_per_40ft", "source"])
    for fn in (from_akshare, from_page):
        try:
            df = fn()
            df = df[df["date"] >= HISTORY_START]
            if not df.empty:
                merge_csv(df, OUT, KEYS)
                got.append(df)
                log.info("Drewry via %s: %d rows, %s -> %s", fn.__name__, len(df), df["date"].min(), df["date"].max())
        except Exception as e:
            errors.append(f"{fn.__name__}: {e}")
            log.warning("Drewry %s failed: %s", fn.__name__, e)
    if not got:
        raise RuntimeError("; ".join(errors))
    log.info("Drewry: %d chart values corrected from Drewry releases", apply_corrections())
    return pd.concat(got, ignore_index=True)
