"""Drewry and PortWatch are read only when something new can be there (figures invented)."""
import datetime as dt

import pandas as pd
import pytest

from narrows import alerts
from narrows.sources import context, drewry, portwatch


def test_drewry_page_read_once_a_week(tmp_path, monkeypatch):
    out = tmp_path / "wci.csv"
    monkeypatch.setattr(drewry, "OUT", out)
    rows = [{"date": "2026-12-17", "route": r, "usd_per_40ft": 1000, "source": "drewry_page"} for r in drewry.ROUTES]
    pd.DataFrame(rows).to_csv(out, index=False)
    assert drewry._have_this_week(dt.date(2026, 12, 17))      # Thursday, already read
    assert drewry._have_this_week(dt.date(2026, 12, 23))      # next Wednesday: nothing new yet
    assert not drewry._have_this_week(dt.date(2026, 12, 24))  # next Thursday: read again


def test_portwatch_is_retried_only_when_needed(tmp_path, monkeypatch):
    status = tmp_path / "status.json"
    monkeypatch.setattr(portwatch, "STATUS_FILE", status)
    monkeypatch.setattr(portwatch, "CLEAN", tmp_path)
    pd.DataFrame({"date": ["2026-12-13"]}).to_csv(tmp_path / "portwatch_straits.csv", index=False)
    status.write_text('{"portwatch_straits": {"ok": false}}')
    assert portwatch.retry_due(dt.date(2026, 12, 22))      # the last read failed
    status.write_text('{"portwatch_straits": {"ok": true}}')
    assert not portwatch.retry_due(dt.date(2026, 12, 23))  # Wednesday: the daily run is enough
    assert portwatch.retry_due(dt.date(2026, 12, 24))      # Thursday, week of 20 Dec missing
    pd.DataFrame({"date": ["2026-12-20"]}).to_csv(tmp_path / "portwatch_straits.csv", index=False)
    assert not portwatch.retry_due(dt.date(2026, 12, 25))


@pytest.mark.parametrize("text, count, rate", [
    ("Tracker - 18 Dec 2026 Cancelled Sailings Tracker Weekly analysis: 18 Dec 2026 indicates 9% of planned sailings", None, 9),
    ("November 2026 Cancelled Sailings Tracker Weekly analysis: 13 Nov 2026 41 cancelled sailings out of 700 scheduled, a 6% cancellation rate", 41, 6),
])
def test_cancelled_sailings_never_reads_the_year(tmp_path, monkeypatch, text, count, rate):
    monkeypatch.setattr(context, "PRIVATE_CLEAN", tmp_path)
    monkeypatch.setattr(context, "get", lambda url: type("R", (), {"text": f"<p>{text}</p>"}))
    row = context.cancelled_sailings().iloc[0]
    assert (row["blank_sailings"] == count if count else pd.isna(row["blank_sailings"])) and row["cancellation_rate_pct"] == rate


def test_week_53_keeps_its_number_and_borrows_week_52(tmp_path, monkeypatch):
    days = pd.date_range("2018-12-31", "2027-01-03")
    ships = 50 + 10 * (days >= "2026-12-28") + 5 * (days < "2020-01-01")
    pd.DataFrame({"date": days.strftime("%Y-%m-%d"), "strait": "Suez Canal", "n_total": ships, "n_container": 10}).to_csv(tmp_path / "portwatch_straits.csv", index=False)
    monkeypatch.setattr(alerts, "CLEAN", tmp_path)
    last = alerts.build().iloc[-1]
    assert (last["week_end"], last["iso_week"], last["normal"]) == ("2027-01-03", 53, 55.0)
    assert last["gap_prev_year_pct"] == 20.0  # against week 52 of 2025, not of 2026
