"""Drewry and PortWatch are read only when something new can be there (figures invented)."""
import datetime as dt

import pandas as pd

from narrows.sources import drewry


def test_drewry_page_read_once_a_week(tmp_path, monkeypatch):
    out = tmp_path / "wci.csv"
    monkeypatch.setattr(drewry, "OUT", out)
    rows = [{"date": "2026-12-17", "route": r, "usd_per_40ft": 1000, "source": "drewry_page"} for r in drewry.ROUTES]
    pd.DataFrame(rows).to_csv(out, index=False)
    assert drewry._have_this_week(dt.date(2026, 12, 17))      # Thursday, already read
    assert drewry._have_this_week(dt.date(2026, 12, 23))      # next Wednesday: nothing new yet
    assert not drewry._have_this_week(dt.date(2026, 12, 24))  # next Thursday: read again
