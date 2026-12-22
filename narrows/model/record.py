"""Official forecast record: the model version, the lock, and the public score.

Every Thursday the forecasts of the current version are appended to data/model/forecast_log.csv.
A row is written once and never changed. Rules, row by row, all dates in UTC:
- the target must still be open: locked strictly before `target_week`, whatever the age of the data;
- a freight row must start from this Thursday's Drewry value;
- a key (model, kind, target, h, week) already in the log is never written again, and a missing key
  can still be added by a later run of the same lock window.
A row that cannot be locked is listed with its reason in forecast_skipped.csv. Once the outcome is known,
forecast_scores.csv marks each logged forecast "scored" or "not_scored" (outcome never published): only
"scored" rows enter the record. None of these files holds a Drewry rate, only probabilities, our own
range in %, the outcome class (down / stable / up) and the scores.

Settings (first official Thursday, lock window) are in config/model.json. Version history: CHANGELOG.md.

Command line, used by the daily workflow:
  python -m narrows.model.record window   # prints open=true|false
  python -m narrows.model.record check    # exit 1 if a forecast of this window is neither locked nor skipped
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from ..common import CONFIG, DATA
from . import engines as E

CFG = json.loads((CONFIG / "model.json").read_text(encoding="utf-8"))
MODEL_VERSION = CFG["version"]
OFFICIAL_FROM = dt.date.fromisoformat(CFG["official_from"])
OPENS = dt.time.fromisoformat(CFG["lock_window"]["opens_thursday_utc"])
LOG = DATA / "model" / "forecast_log.csv"
SKIPPED = DATA / "model" / "forecast_skipped.csv"
SCORES = DATA / "model" / "forecast_scores.csv"
KEY = ["model", "kind", "target", "h", "week"]
PROBS = ["p_down", "p_stable", "p_up", "p_ref_down", "p_ref_stable", "p_ref_up"]
RANGE = ["q10", "q50", "q90"]
# stage: "before" = locked before the target period starts; "during" = the target week was already running
COLS = KEY + ["target_week", "stage", "band", *PROBS, *RANGE, "n_train", "made", "locked_at"]
SKIP_COLS = KEY + ["target_week", "reason", "noted_at"]
SCORE_COLS = KEY + ["target_week", "status", "reason", "outcome", "rps", "rps_no_change", "hit"]
EXPECTED = {"freight": [(t, h) for t in ("shanghai_rotterdam", "shanghai_genoa") for h in CFG["horizons_weeks"]],
            "traffic": [(t, h) for t in ("hormuz", "suez", "bab", "cape_share") for h in CFG["horizons_weeks"]]}


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _utc(now: dt.datetime | None) -> dt.datetime:
    now = now or utc_now()
    if now.tzinfo is None:
        raise ValueError("the lock needs a time with its time zone")
    return now.astimezone(dt.timezone.utc)


def _stamp(now: dt.datetime) -> str:
    return now.strftime("%Y-%m-%dT%H:%M:%SZ")


def _thursday(now: dt.datetime) -> dt.date:
    """Thursday of the current ISO week."""
    return now.date() - dt.timedelta(days=now.weekday() - 3)


def window_open(now: dt.datetime | None = None) -> bool:
    """Thursday from the opening time, then all of Friday (catch-up when GitHub runs late)."""
    now = _utc(now)
    return (now.weekday() == 3 and now.time() >= OPENS) or now.weekday() == 4


def _read(path: Path, cols: list[str]) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=cols)
    d = pd.read_csv(path, dtype=str, keep_default_na=False)
    if d.duplicated(KEY).any():
        raise ValueError(f"{path.name}: the same forecast appears twice")
    return d


def _keys(d: pd.DataFrame) -> list[tuple]:
    return list(map(tuple, d[KEY].astype(str).to_numpy())) if len(d) else []


def _check_probabilities(r: pd.DataFrame) -> None:
    p = r[PROBS].astype(float).to_numpy()
    ok = np.isfinite(p).all() and (p >= 0).all() and (abs(p[:, :3].sum(1) - 1) < .005).all() and (abs(p[:, 3:].sum(1) - 1) < .005).all()
    if not ok:
        raise ValueError("a forecast has missing or inconsistent probabilities: nothing is locked")


def _refusal(r: pd.Series, kind: str, now: dt.datetime) -> str:
    """Why this row cannot enter the record ('' if it can)."""
    today = now.date()
    week, target, made = (dt.date.fromisoformat(str(r[c])) for c in ("week", "target_week", "made"))
    if kind == "freight" and week != _thursday(now):
        return "thursday_data_missing"
    if target <= today:
        return "target_closed"
    if not week <= made <= today:
        return "inconsistent_dates"
    return ""


def lock(rows: pd.DataFrame, kind: str, now: dt.datetime | None = None, path: Path = LOG, skipped: Path | None = None) -> int:
    """Append the admissible forecasts of `rows` to the log. Returns the number of rows written.

    kind: 'freight' (week = the Thursday of the Drewry release) or 'traffic' (week = last complete PortWatch week).
    """
    now = _utc(now)
    skipped = skipped or path.with_name(SKIPPED.name)
    if rows.empty or now.date() < OFFICIAL_FROM or not window_open(now):
        return 0
    _check_probabilities(rows)
    r = rows.copy()
    r["kind"] = kind
    if "band_pct" in r:
        r["band"] = r["band_pct"]
    for c in RANGE:
        if c not in r:
            r[c] = ""
    start = pd.to_datetime(r["target_week"]).dt.date - dt.timedelta(days=0 if kind == "freight" else 6)
    r["stage"] = ["before" if s > now.date() else "during" for s in start]
    r["locked_at"] = _stamp(now)
    r["reason"] = [_refusal(x, kind, now) for _, x in r.iterrows()]
    old = _read(path, COLS)
    have = set(_keys(old))
    if kind == "traffic":
        _note_stale_traffic(r, old, now, skipped)
    new = r[(r["reason"] == "") & np.array([k not in have for k in _keys(r)])][COLS].astype(str)
    if new.duplicated(KEY).any():
        raise ValueError("the same forecast was computed twice: nothing is locked")
    if len(new):
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.concat([old.reindex(columns=COLS, fill_value=""), new], ignore_index=True).to_csv(path, index=False)
    _note_skipped(r[r["reason"] != ""], kind, now, skipped, have | set(_keys(new)))
    return len(new)


def _note_stale_traffic(r: pd.DataFrame, old: pd.DataFrame, now: dt.datetime, path: Path) -> None:
    """PortWatch gave no new week since the last Thursday: the only computable forecasts are already in the log.

    The missing ones are those of the week that ended last Sunday. They leave the list if that week arrives
    before the window closes.
    """
    sunday = _thursday(now) - dt.timedelta(days=4)
    earlier = set(_keys(old[old["locked_at"].str[:10] < _thursday(now).isoformat()]))
    late = r[(r["week"].astype(str) < sunday.isoformat()) & np.array([k in earlier for k in _keys(r)])].copy()
    if late.empty:
        return
    late["week"] = sunday.isoformat()
    late["target_week"] = [(sunday + dt.timedelta(weeks=int(h))).isoformat() for h in late["h"]]
    late["reason"] = "traffic_data_missing"
    _note_skipped(late, "traffic", now, path, set(_keys(old)))


def _note_skipped(bad: pd.DataFrame, kind: str, now: dt.datetime, path: Path, locked: set) -> None:
    """Keep a trace of what could not be locked. A row locked later in the window leaves the list."""
    old = _read(path, SKIP_COLS)
    bad = bad.copy()
    if len(bad):
        late = bad["reason"] == "thursday_data_missing"  # the missing forecast is this Thursday's, not the older one computed
        thu = _thursday(now)
        bad.loc[late, "week"] = thu.isoformat()
        bad.loc[late, "target_week"] = [(thu + dt.timedelta(weeks=int(h))).isoformat() for h in bad.loc[late, "h"]]
        bad["noted_at"] = _stamp(now)
        have = set(_keys(old))
        bad = bad[[k not in have for k in _keys(bad)]][SKIP_COLS].astype(str)
    out = pd.concat([old, bad.reindex(columns=SKIP_COLS)], ignore_index=True)
    out = out[[k not in locked for k in _keys(out)]] if len(out) else out
    if len(out) or path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(path, index=False)


def publish(rows: pd.DataFrame, kind: str, now: dt.datetime | None = None, path: Path = LOG) -> pd.DataFrame:
    """Rows for the 'current forecasts' file, with a status that comes from the log, never from the calendar.

    locked: the key is in the log, and every published value is the logged one;
    closed: the target was already over when the row was computed (kept for information, outside the record);
    trial: before the first official Thursday; unlocked: computed but not in the log.
    """
    now = _utc(now)
    out = rows.astype(object).copy()
    log = _read(path, COLS).set_index(KEY)
    rest = "trial" if now.date() < OFFICIAL_FROM else "unlocked"
    status, at = [], []
    for i, r in out.iterrows():
        key = tuple(str(x) for x in (r["model"], kind, r["target"], r["h"], r["week"]))
        if key in log.index:
            got = log.loc[key]
            for c in [*PROBS, *RANGE, "n_train", "made", "target_week"]:
                if c in out.columns:
                    out.at[i, c] = got[c]
            out.at[i, "band_pct" if "band_pct" in out.columns else "band"] = got["band"]
            status.append("locked"); at.append(got["locked_at"])
        else:
            status.append("closed" if dt.date.fromisoformat(str(r["target_week"])) < now.date() else rest); at.append("")
    out["status"], out["locked_at"] = status, at
    return out


def score(outcomes: pd.DataFrame, path: Path = LOG, out: Path = SCORES) -> pd.DataFrame:
    """Score every logged forecast whose outcome is known, and mark those whose outcome will never be.

    outcomes: columns kind, target, h, week, change (the realised move, % or points) and, optionally,
    missing (True when the target date has passed without a published value). Only the class is written
    out, never the move itself (Drewry moves stay private). Forecasts still waiting are simply absent.
    """
    if not path.exists():
        return pd.DataFrame(columns=SCORE_COLS)
    log = _read(path, COLS)
    o = outcomes.copy()
    o["missing"] = o["missing"].astype(bool) if "missing" in o else False
    on = ["kind", "target", "h", "week"]
    o[on] = o[on].astype(str)
    if o.duplicated(on).any():
        raise ValueError("two outcomes for the same forecast")
    rows = []
    for _, r in log.merge(o[on + ["change", "missing"]], on=on, how="left").iterrows():
        row = {**{c: r[c] for c in KEY}, "target_week": r["target_week"], "status": "not_scored", "reason": "",
               "outcome": "", "rps": "", "rps_no_change": "", "hit": ""}
        if r["locked_at"][:10] >= r["target_week"]:
            row["reason"] = "locked_after_target"
        elif pd.notna(r["change"]):
            k = int(E.classify(np.array([float(r["change"])]), float(r["band"]))[0])
            p = r[["p_down", "p_stable", "p_up"]].to_numpy(float)
            ref = r[["p_ref_down", "p_ref_stable", "p_ref_up"]].to_numpy(float)
            row.update(status="scored", outcome=["down", "stable", "up"][k], rps=round(E.rps(p, k), 4),
                       rps_no_change=round(E.rps(ref, k), 4), hit=int(np.argmax(p) == k))
        elif r["missing"] is True:
            row["reason"] = "outcome_not_published"
        else:
            continue
        rows.append(row)
    s = pd.DataFrame(rows, columns=SCORE_COLS)
    s.to_csv(out, index=False)
    return s


def check(now: dt.datetime | None = None, path: Path = LOG, skipped: Path | None = None) -> list[str]:
    """Forecasts expected in this week's lock window that are neither in the log nor in the list of skipped rows.

    Also run on Saturday, so that a window missed altogether (no run on Thursday or Friday) is reported once.
    """
    now = _utc(now)
    if now.date() < OFFICIAL_FROM or not (window_open(now) or now.weekday() == 5):
        return []
    thu = _thursday(now)
    log, skip = _read(path, COLS), _read(skipped or path.with_name(SKIPPED.name), SKIP_COLS)
    seen = set()
    for d, stamp in ((log, "locked_at"), (skip, "noted_at")):
        d = d[(d["model"] == MODEL_VERSION) & (d[stamp].str[:10] >= thu.isoformat())]
        seen |= set(zip(d["kind"], d["target"], d["h"].astype(str)))
    return [f"{kind} {t} {h} wk" for kind, slots in EXPECTED.items() for t, h in slots if (kind, t, str(h)) not in seen]


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "window":
        print(f"open={'true' if window_open() else 'false'}")
    elif cmd == "check":
        lost = check()
        print("\n".join(f"::error::no trace of this forecast: {x}" for x in lost) or "every expected forecast is locked or listed as skipped")
        sys.exit(1 if lost else 0)
    else:
        sys.exit("usage: python -m narrows.model.record window|check")
