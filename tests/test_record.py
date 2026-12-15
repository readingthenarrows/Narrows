"""The forecast log is append-only and scores never need a Drewry rate (all figures invented)."""
import datetime as dt

import pandas as pd

from narrows.model import record

THU = dt.date(2026, 12, 17)


def rows(week="2026-12-17", p_up=0.6):
    return pd.DataFrame([{"model": record.MODEL_VERSION, "made": THU.isoformat(), "week": week, "target": "shanghai_rotterdam",
                          "h": 1, "target_week": "2026-12-24", "band_pct": 2.0, "p_down": 0.1, "p_stable": 0.3,
                          "p_up": p_up, "p_ref_down": 0.33, "p_ref_stable": 0.34, "p_ref_up": 0.33, "n_train": 160}])


def test_lock_once_and_never_overwrite(tmp_path):
    log = tmp_path / "log.csv"
    assert record.lock(rows(), "freight", THU, log) == 1
    assert record.lock(rows(p_up=0.9), "freight", THU + dt.timedelta(days=1), log) == 0
    assert pd.read_csv(log)["p_up"].tolist() == [0.6]
    assert record.is_locked(rows(), "freight", log)


def test_no_lock_before_start_off_days_or_stale_week(tmp_path):
    log = tmp_path / "log.csv"
    assert record.lock(rows(week="2026-12-10"), "freight", dt.date(2026, 12, 10), log) == 0  # trial period
    assert record.lock(rows(), "freight", THU + dt.timedelta(days=4), log) == 0  # Monday
    assert record.lock(rows(week="2026-12-10"), "freight", THU, log) == 0  # last week's Drewry value
    assert not log.exists()


def test_score(tmp_path):
    log, out = tmp_path / "log.csv", tmp_path / "s.csv"
    record.lock(rows(), "freight", THU, log)
    o = pd.DataFrame([{"kind": "freight", "target": "shanghai_rotterdam", "h": 1, "week": "2026-12-17", "change": 5.0}])
    s = record.score(o, log, out)
    assert s.loc[0, "outcome"] == "up" and s.loc[0, "hit"] == 1
    assert s.loc[0, "rps"] < s.loc[0, "rps_no_change"]
    assert "change" not in pd.read_csv(out).columns
