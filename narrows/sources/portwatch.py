"""IMF PortWatch: daily transit calls through straits and daily port calls.

Public ArcGIS FeatureServer, max 1000 records per request, so we page with resultOffset.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, timedelta

import pandas as pd

from ..common import CLEAN, HISTORY_START, STATUS_FILE, get, log, merge_csv, session

BASE = "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"
CHOKEPOINTS_URL = f"{BASE}/Daily_Chokepoints_Data/FeatureServer/0/query"
PORTS_URL = f"{BASE}/Daily_Ports_Data/FeatureServer/0/query"

# Straits on the Asia -> Europe corridor (PortWatch names)
CHOKEPOINTS = [
    "Suez Canal", "Bab el-Mandeb Strait", "Cape of Good Hope", "Malacca Strait",
    "Strait of Hormuz", "Gibraltar Strait", "Bosporus Strait", "Taiwan Strait",
]
# Ports on the corridor (PortWatch names)
PORTS = [
    "Rotterdam", "Antwerp", "Hamburg", "Genoa", "Piraeus",
    "Singapore", "Colombo", "Jeddah", "Shanghai", "Tanjung Pelepas",
]


# ArcGIS quota is shared with other users and can stay saturated for hours. Each source gets a
# time budget so waiting on 429s can never eat the whole job (30 min) and block the other sources.
# The retries of the odds workflow set a shorter one.
BUDGET_S = int(os.environ.get("PORTWATCH_BUDGET_S", 8 * 60))
_deadline = 0.0


def _start_budget() -> None:
    global _deadline
    _deadline = time.monotonic() + BUDGET_S


def _fetch(url: str, where: str, fields: str, order: bool = True) -> pd.DataFrame:
    sess = session()
    rows, offset = [], 0
    while True:
        params = {"where": where, "outFields": fields, "resultOffset": offset, "resultRecordCount": 1000, "f": "json"}
        if order:
            params["orderByFields"] = "date ASC"
        for attempt in range(4):
            js = get(url, params=params, sess=sess).json()
            err = js.get("error")
            # ArcGIS shares a per-minute quota: on 429, wait for the window to reset and retry
            if err and err.get("code") == 429 and attempt < 3 and time.monotonic() + 65 < _deadline:
                log.warning("PortWatch quota hit, waiting 65 s (try %d/3)", attempt + 1)
                time.sleep(65)
                continue
            break
        if "error" in js:
            raise RuntimeError(js["error"])
        feats = js.get("features", [])
        rows += [f["attributes"] for f in feats]
        if len(feats) < 1000 and not js.get("exceededTransferLimit"):
            break
        offset += len(feats)
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    # Chokepoints return epoch milliseconds; Ports uses a DateOnly field returned as text
    if pd.api.types.is_numeric_dtype(df["date"]):
        df["date"] = pd.to_datetime(df["date"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")
    else:
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    return df


def retry_due(today: date | None = None) -> bool:
    """Should the odds workflow try PortWatch again between two daily runs?

    Yes when the last read failed, and on Thursday and Friday (lock window) while last week is still missing.
    Otherwise no request is sent: the quota is shared with every PortWatch user.
    """
    today = today or date.today()
    status = json.loads(STATUS_FILE.read_text()) if STATUS_FILE.exists() else {}
    if not status.get("portwatch_straits", {}).get("ok", False):
        return True
    if today.weekday() not in (3, 4):
        return False
    last = pd.read_csv(CLEAN / "portwatch_straits.csv", usecols=["date"])["date"].max()
    return last < (today - timedelta(days=today.weekday() + 1)).isoformat()


def _names_clause(field: str, names: list[str]) -> str:
    quoted = ",".join("'" + n.replace("'", "''") + "'" for n in names)
    return f"{field} IN ({quoted})"


def chokepoints(start: str = HISTORY_START) -> pd.DataFrame:
    _start_budget()
    where = f"{_names_clause('portname', CHOKEPOINTS)} AND date >= DATE '{start}'"
    df = _fetch(CHOKEPOINTS_URL, where, "date,portid,portname,n_total,n_container,n_tanker,n_dry_bulk,capacity,capacity_container")
    if df.empty:
        raise RuntimeError("PortWatch chokepoints returned no rows")
    df = df.rename(columns={"portname": "strait"})
    merge_csv(df, CLEAN / "portwatch_straits.csv", ["date", "strait"])
    log.info("PortWatch straits: %d rows, last %s", len(df), df["date"].max())
    return df


def ports(start: str = HISTORY_START) -> pd.DataFrame:
    """One request per port and year (at most 366 rows): this layer rejects deep pagination."""
    from datetime import date as _date, timedelta as _td

    path = CLEAN / "portwatch_ports.csv"
    recent_call = (_date.today() - _date.fromisoformat(start)).days <= 90
    if recent_call and path.exists():
        last = pd.read_csv(path, usecols=["date"])["date"].max()
        # PortWatch updates once a week (Tuesday): ports are context, so read them on Tuesday and
        # Wednesday, or when our copy is more than 9 days old. Each port is one request on a quota
        # shared with every PortWatch user.
        if _date.today().weekday() not in (1, 2) and (_date.today() - _date.fromisoformat(last)).days <= 9:
            log.info("PortWatch ports: up to date (last %s), skipped until Tuesday", last)
            return pd.DataFrame()
        start = max(start, (_date.fromisoformat(last) - _td(days=7)).isoformat())

    _start_budget()
    frames = []
    # Short window (daily run): one request per port. Long window (backfill): one per port and year.
    recent = (_date.today() - _date.fromisoformat(start)).days <= 90
    years = [None] if recent else range(int(start[:4]), _date.today().year + 1)
    quota_fails = 0
    for port in PORTS:
        if quota_fails >= 2:
            log.warning("PortWatch ports: quota still exhausted, giving up for this run")
            break
        for year in years:
            where = f"portname = '{port}' AND " + (f"date >= DATE '{start}'" if year is None else f"year = {year}")
            try:
                part = _fetch(PORTS_URL, where, "*", order=False)
            except Exception as e:
                log.warning("PortWatch port %s %s failed: %s", port, year or start, e)
                quota_fails += "429" in str(e)
                continue
            if not part.empty:
                frames.append(part)
    if not frames:
        raise RuntimeError("PortWatch ports returned no rows")
    df = pd.concat(frames, ignore_index=True)
    df = df[df["date"] >= start].drop(columns=[c for c in ("ObjectId",) if c in df.columns])
    df = df.rename(columns={"portname": "port"})
    merge_csv(df, CLEAN / "portwatch_ports.csv", ["date", "port"])
    log.info("PortWatch ports: %d rows, %d ports, last %s", len(df), df["port"].nunique(), df["date"].max())
    return df


if __name__ == "__main__":
    if sys.argv[1:] != ["due"]:
        sys.exit("usage: python -m narrows.sources.portwatch due")
    print(f"due={'true' if retry_due() else 'false'}")
