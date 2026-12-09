# Changelog

Versions of the Narrows model and repository. Forecast records keep the model version that produced them.

## 2026-12-09

- Odds: `prediction_markets.csv` (20 MB, +3 MB a day) is replaced by `prediction_markets_latest.csv` (last snapshot) and monthly history files in `data/clean/prediction_markets/`, which keep an outcome only when its probability moves by 1 point or more, plus one full snapshot a day.
- PortWatch: retries on ArcGIS quota errors (429).
- `LICENSE` is now the plain MIT text; data terms moved to `DATA_LICENSE.md`.

## Unreleased

- Public repository restarted on 4 December 2026 without any Drewry data in its history; Drewry
  series are collected into a private repository.
- Backtest of the traffic forecasts (Hormuz, Suez, Bab el-Mandeb, Cape share), same rules as the
  freight backtest (`scripts/traffic_backtest.py`).
- Normal traffic and green / orange / red alerts for each strait.
- Hourly snapshot of chokepoint markets on Polymarket and Kalshi.

## v0.1 (to be frozen before the first locked forecast, January 2027)

- Direction forecasts (down / stable / up) at 1 and 4 weeks for Drewry WCI Shanghai → Rotterdam and
  Shanghai → Genoa, scored with the RPS against "nothing changes" and "trend continues".
