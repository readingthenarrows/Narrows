# Changelog

Versions of the Narrows model and repository. Forecast records keep the model version that produced them.

## 2026-12-22

- PortWatch: while the daily read fails, or last week is missing on Thursday and Friday, the odds workflow tries again
  (a few times a day) and locks the traffic forecasts if the data arrive inside the lock window.
- Traffic forecasts that cannot be locked because PortWatch published no new week are listed in `forecast_skipped.csv`
  (`traffic_data_missing`).
- ISO week 53 keeps its number, is compared with week 52 of the reference years and of the year before, and can start a
  traffic forecast (it had no normal, so it was ignored). Past forecasts and scores do not change.
- Cancelled sailings: the year was read as the number of sailings. The count is now empty when Drewry gives only the rate.

## v0.2 (15 Dec 2026, first locked forecast Thursday 17 Dec 2026)

- First version scored live. Every Thursday its 12 forecasts are appended to `data/model/forecast_log.csv`
  (written once, never changed), then scored in
  `data/model/forecast_scores.csv` once the outcome is known (`scripts/score_week.py`, `narrows/model/record.py`).
- Freight (Drewry WCI Shanghai → Rotterdam and → Genoa): same settings as v0.1 (average of ordinal logit,
  gradient boosting and random forest), trained on corrected Drewry history.
- Traffic (Suez, Bab el-Mandeb, Hormuz transits; Cape share): ordinal logistic regression, added to the model.
- Drewry history: 17 chart values that contradict Drewry's own weekly release (typos, and the week of
  3 Nov 2022 where the chart repeated the previous week) are replaced by the release values. The list stays in
  the private data repository; corrections are reapplied after every collection.
- Lock rules, checked row by row with the real UTC time (`config/model.json`, `lock_window`): window open from Thursday
  15:30 UTC to Friday 23:59 UTC, the target period must not be over, and a freight forecast must start from this
  Thursday's Drewry value. Each row stores `locked_at`, its 80 % range and whether the target week was already
  running (`stage`). A refused row goes to `forecast_skipped.csv` with its reason.
- Scores: outcomes are matched by date, and an interpolated Drewry week (no release) is never used as an outcome:
  the forecast is marked `not_scored`.
- The published status comes from the log, not from the calendar. The daily workflow runs freight, traffic and scoring
  separately, keeps what worked, and ends in error if a step crashed.
- The reference probabilities (historical frequency of each class) are stored with each forecast, so the live score needs no rate.

## v0.1 (frozen 15 Dec 2026)

- Freight only, tested on past data, never scored live. Its walk-forward record is kept unchanged in
  `data/model/archive/v0.1/`.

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

## v0.1 settings (10 Nov 2026)

- Direction forecasts (down / stable / up) at 1 and 4 weeks for Drewry WCI Shanghai → Rotterdam and
  Shanghai → Genoa, scored with the RPS against historical frequencies ("nothing changes" at the time) and "trend continues".
