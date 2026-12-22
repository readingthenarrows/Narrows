"""The forecast log is append-only, prospective, and scores never need a Drewry rate (all figures invented).

Dates are injected and every file is temporary: the real log is never read or written here.
"""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd
import pytest

from narrows.model import record

UTC = dt.timezone.utc
THU = dt.datetime(2026, 12, 17, 15, 42, tzinfo=UTC)
FRI = dt.datetime(2026, 12, 18, 6, 20, tzinfo=UTC)
ROUTES, STRAITS = ("shanghai_rotterdam", "shanghai_genoa"), ("hormuz", "suez", "bab", "cape_share")


def rows(targets, week, made, p_up=0.5, band="band"):
    w = dt.date.fromisoformat(week)
    return pd.DataFrame([{"model": record.MODEL_VERSION, "made": made, "week": week, "target": t, "h": h,
                          "target_week": (w + dt.timedelta(weeks=h)).isoformat(), band: 2.0,
                          "p_down": round(0.7 - p_up, 4), "p_stable": 0.3, "p_up": p_up,
                          "p_ref_down": 0.33, "p_ref_stable": 0.34, "p_ref_up": 0.33, "n_train": 160}
                         for t in targets for h in (1, 4)])


def freight(week="2026-12-17", made="2026-12-17", p_up=0.5):
    return rows(ROUTES, week, made, p_up, "band_pct").assign(q10=-3.0, q50=2.0, q90=9.0)


def traffic(week="2026-12-13", made="2026-12-17", p_up=0.5):
    return rows(STRAITS, week, made, p_up)


def read(p):
    return pd.read_csv(p, dtype=str, keep_default_na=False)


@pytest.fixture
def log(tmp_path):
    return tmp_path / "forecast_log.csv"


# --- witness case of the 15 Dec audit: PortWatch stopped at 6 Dec, run of the 15th, lock on the 17th
def test_closed_targets_never_enter_the_log(log, tmp_path):
    old = traffic(week="2026-12-06", made="2026-12-15")
    assert record.lock(old, "traffic", THU, log) == 4
    got, skip = read(log), read(tmp_path / "forecast_skipped.csv")
    assert set(got["target_week"]) == {"2027-01-03"} and set(got["h"]) == {"4"}
    assert set(skip["target_week"]) == {"2026-12-13"} and set(skip["reason"]) == {"target_closed"} and len(skip) == 4


def test_valid_thursday_locks_twelve_and_says_which_weeks_had_started(log):
    assert record.lock(freight(), "freight", THU, log) == 4
    assert record.lock(traffic(), "traffic", THU, log) == 8
    got = read(log)
    assert len(got) == 12 and not got.duplicated(record.KEY).any()
    assert set(got[got["kind"] == "freight"]["stage"]) == {"before"}
    t = got[got["kind"] == "traffic"].set_index(["target", "h"])["stage"]
    assert t["suez", "1"] == "during" and t["suez", "4"] == "before"  # week of 14-20 Dec already running on the 17th
    assert set(got["locked_at"]) == {"2026-12-17T15:42:00Z"}
    assert record.check(THU, log) == []


def test_identical_rerun_changes_nothing(log):
    record.lock(freight(), "freight", THU, log)
    before = log.read_bytes()
    assert record.lock(freight(), "freight", THU, log) == 0
    assert record.lock(freight(p_up=0.65, made="2026-12-18"), "freight", FRI, log) == 0
    assert log.read_bytes() == before


def test_friday_catches_up_and_fills_a_partial_week(log):
    assert record.lock(freight().head(1), "freight", THU, log) == 1
    first = read(log).iloc[0].to_dict()
    assert record.lock(freight(p_up=0.65, made="2026-12-18"), "freight", FRI, log) == 3
    got = read(log)
    assert len(got) == 4 and got.iloc[0].to_dict() == first
    assert set(got.iloc[1:]["locked_at"]) == {"2026-12-18T06:20:00Z"}


@pytest.mark.parametrize("now", [
    dt.datetime(2026, 12, 10, 16, 0, tzinfo=UTC),   # Thursday before the first official one
    dt.datetime(2026, 12, 17, 15, 29, tzinfo=UTC),  # Thursday, before the window opens
    dt.datetime(2026, 12, 19, 0, 1, tzinfo=UTC),    # Saturday
    dt.datetime(2026, 12, 21, 9, 0, tzinfo=UTC),    # manual run on a Monday
])
def test_nothing_is_locked_outside_the_window(log, now):
    assert record.lock(freight(), "freight", now, log) == 0
    assert not log.exists()
    out = record.publish(freight(), "freight", now, log)
    assert "locked" not in set(out["status"])


def test_the_clock_is_utc(log):
    paris = dt.timezone(dt.timedelta(hours=1))
    assert not record.window_open(dt.datetime(2026, 12, 17, 16, 0, tzinfo=paris))   # 15:00 UTC
    assert record.window_open(dt.datetime(2026, 12, 19, 0, 30, tzinfo=paris))       # still Friday in UTC
    with pytest.raises(ValueError):
        record.lock(freight(), "freight", dt.datetime(2026, 12, 17, 16, 0), log)


def test_missing_drewry_release_is_traced_then_recovered(log, tmp_path):
    stale = freight(week="2026-12-10")
    assert record.lock(stale, "freight", THU, log) == 0 and not log.exists()
    skip = read(tmp_path / "forecast_skipped.csv")
    assert len(skip) == 4 and set(skip["week"]) == {"2026-12-17"} and set(skip["reason"]) == {"thursday_data_missing"}
    record.lock(stale, "freight", FRI, log)
    assert len(read(tmp_path / "forecast_skipped.csv")) == 4  # no duplicate
    assert record.lock(freight(made="2026-12-18"), "freight", FRI, log) == 4
    assert read(tmp_path / "forecast_skipped.csv").empty


def test_late_traffic_keeps_both_origins_without_duplicates(log):
    record.lock(traffic(week="2026-12-06"), "traffic", THU, log)
    assert record.lock(traffic(made="2026-12-18"), "traffic", FRI, log) == 8
    got = read(log)
    assert len(got) == 12 and not got.duplicated(record.KEY).any()


def test_target_on_the_lock_day_is_refused(log):
    r = traffic(week="2026-12-11")
    assert record.lock(r[r["h"] == 1], "traffic", FRI, log) == 0


def test_row_computed_in_the_future_is_refused(log, tmp_path):
    assert record.lock(traffic(made="2026-12-25"), "traffic", THU, log) == 0
    assert set(read(tmp_path / "forecast_skipped.csv")["reason"]) == {"inconsistent_dates"}


def test_broken_probabilities_stop_the_lock(log):
    bad = freight()
    bad.loc[0, "p_up"] = float("nan")
    with pytest.raises(ValueError):
        record.lock(bad, "freight", THU, log)
    assert not log.exists()


def test_published_status_and_values_come_from_the_log(log):
    record.lock(freight().head(1), "freight", THU, log)
    out = record.publish(freight(p_up=0.65), "freight", FRI, log)
    assert out["status"].tolist() == ["locked", "unlocked", "unlocked", "unlocked"]
    assert float(out.loc[0, "p_up"]) == 0.5 and float(out.loc[1, "p_up"]) == 0.65
    assert out.loc[0, "locked_at"] == "2026-12-17T15:42:00Z"
    tr = record.publish(traffic(week="2026-12-06", made="2026-12-15"), "traffic", dt.datetime(2026, 12, 15, 12, tzinfo=UTC), log)
    assert set(tr[tr["h"] == 1]["status"]) == {"closed"} and set(tr[tr["h"] == 4]["status"]) == {"trial"}


def test_check_reports_forecasts_without_any_trace(log):
    assert record.check(dt.datetime(2026, 12, 15, 12, tzinfo=UTC), log) == []
    record.lock(freight(), "freight", THU, log)
    assert len(record.check(THU, log)) == 8  # the traffic step never ran
    assert len(record.check(dt.datetime(2026, 12, 26, 9, tzinfo=UTC), log)) == 12  # window of 24-25 Dec missed


def outcome(h=1, change=5.0, missing=False):
    return {"kind": "freight", "target": "shanghai_rotterdam", "h": h, "week": "2026-12-17", "change": change, "missing": missing}


def test_score_separates_scored_not_scored_and_pending(log, tmp_path):
    record.lock(freight(), "freight", THU, log)
    o = pd.DataFrame([outcome(), outcome(4, float("nan"), True),
                      dict(outcome(1, float("nan")), target="shanghai_genoa")])
    s = record.score(o, log, tmp_path / "s.csv")
    assert s["status"].tolist() == ["scored", "not_scored"]  # Genoa is still waiting: not in the file
    assert s.loc[0, "outcome"] == "up" and s.loc[0, "hit"] == 1 and s.loc[0, "rps"] < s.loc[0, "rps_no_change"]
    assert s.loc[1, "reason"] == "outcome_not_published" and s.loc[1, "rps"] == ""
    assert "change" not in read(tmp_path / "s.csv").columns


def test_a_row_locked_too_late_is_never_scored(log, tmp_path):
    record.lock(freight(), "freight", THU, log)
    d = read(log); d["locked_at"] = "2026-12-24T16:00:00Z"; d.to_csv(log, index=False)
    s = record.score(pd.DataFrame([outcome()]), log, tmp_path / "s.csv")
    assert set(s[s["h"] == "1"]["reason"]) == {"locked_after_target"} and "scored" not in set(s["status"])


def test_interpolated_drewry_week_is_not_an_outcome():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from score_week import outcomes
    weeks = pd.date_range("2026-12-17", periods=5, freq="7D")  # 24 and 31 Dec never published
    d = pd.concat([pd.DataFrame({"week": weeks, "route": r, "usd_per_40ft": [100, 110, 120, 130, 90],
                                 "filled": [False, True, True, False, False]}) for r in ROUTES])
    w = pd.DataFrame({c: [10.0, 12.0] for c in STRAITS}, index=pd.to_datetime(["2026-12-13", "2026-12-27"]))  # 20 Dec incomplete
    o = outcomes(d, w).set_index(["target", "h", "week"])
    assert o.loc[("shanghai_rotterdam", 1, "2026-12-17"), "missing"] and pd.isna(o.loc[("shanghai_rotterdam", 1, "2026-12-17"), "change"])
    assert round(o.loc[("shanghai_rotterdam", 4, "2026-12-17"), "change"], 6) == -10
    assert o.loc[("suez", 1, "2026-12-13"), "missing"]            # never the move to 27 Dec
    assert not o.loc[("suez", 1, "2026-12-27"), "missing"]        # still pending


def test_missing_portwatch_week_is_traced_then_recovered(log, tmp_path):
    record.lock(traffic(), "traffic", THU, log)
    thu, fri = THU + dt.timedelta(days=7), FRI + dt.timedelta(days=7)
    assert record.lock(traffic(made="2026-12-24"), "traffic", thu, log) == 0  # still last week's data
    skip = read(tmp_path / "forecast_skipped.csv")
    assert len(skip) == 8 and set(skip["week"]) == {"2026-12-20"} and set(skip["reason"]) == {"traffic_data_missing"}
    assert len(record.check(thu, log)) == 4  # freight only: every traffic forecast has its reason
    record.lock(traffic(made="2026-12-25"), "traffic", fri, log)
    assert len(read(tmp_path / "forecast_skipped.csv")) == 8  # no duplicate
    assert record.lock(traffic(week="2026-12-20", made="2026-12-25"), "traffic", fri, log) == 8
    assert read(tmp_path / "forecast_skipped.csv").empty and len(read(log)) == 16


def test_friday_rerun_after_a_normal_thursday_adds_no_skipped_row(log, tmp_path):
    record.lock(traffic(), "traffic", THU, log)
    record.lock(traffic(made="2026-12-18"), "traffic", FRI, log)
    assert not (tmp_path / "forecast_skipped.csv").exists()
