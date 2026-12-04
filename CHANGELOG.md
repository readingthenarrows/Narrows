# Changelog

Versions of the Narrows model and repository. Forecast records keep the model version that produced them.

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
