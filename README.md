# Narrows · Shipping chokepoint monitor and container freight forecasts

**Red Sea, Suez, Hormuz, Bab el-Mandeb, Malacca, Cape of Good Hope, Gibraltar: daily ship traffic,
alerts, and public, timestamped forecasts of Asia–Europe container freight rates.**

[![Daily data](https://github.com/readingthenarrows/Narrows/actions/workflows/daily.yml/badge.svg)](https://github.com/readingthenarrows/Narrows/actions/workflows/daily.yml)
[![Prediction-market odds](https://github.com/readingthenarrows/Narrows/actions/workflows/odds.yml/badge.svg)](https://github.com/readingthenarrows/Narrows/actions/workflows/odds.yml)
[![Tests](https://github.com/readingthenarrows/Narrows/actions/workflows/tests.yml/badge.svg)](https://github.com/readingthenarrows/Narrows/actions/workflows/tests.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**English** · [Français](README.fr.md) · [Website](https://readingthenarrows.github.io)

Narrows watches ship traffic through six maritime chokepoints and forecasts what it means for
Asia–Europe container freight, one and four weeks ahead. Every forecast is committed here before the
outcome is known, then scored against reality and against a baseline of historical frequencies
(how often each series fell, held or rose in the past).

- Website: [readingthenarrows.github.io](https://readingthenarrows.github.io)
- Weekly locked forecasts start on Thursday 17 December 2026 (model v0.2).
  The [model data folder](data/model/) will contain forecasts in `forecast_log.csv` and scores in `forecast_scores.csv`.
  Each row carries the exact UTC time of its lock. A forecast that could not be locked is listed with its reason
  in `forecast_skipped.csv`, and a week without a published outcome is marked *not scored*, never erased.
  **Star or watch the repository** to follow them.

### Who it is for

- **Procurement and supply chain teams** importing from Asia: is a disruption at Suez or Hormuz about
  to move my landed cost or lead time?
- **Freight and commodity analysts**: an open, reproducible dataset of chokepoint transits since 2019,
  with a normal per week of the year and alert levels.
- **Forecasting and data science**: a walk-forward backtest with a proper scoring rule (RPS), honest
  baselines, and a public track record including misses.

## How it works

```mermaid
flowchart LR
    A[Daily collection] --> B[Normal traffic<br/>per strait]
    B --> C[Alerts<br/>green / orange / red]
    C --> D[Model]
    D --> E[Forecasts locked<br/>every Thursday]
    E --> F[Scores vs<br/>historical frequencies]
```

1. **Collect.** GitHub Actions gather traffic, freight, futures, market and news data every day.
2. **Normal and alerts.** For each strait, the normal is the mean of the same ISO week in 2019 and
   January–October 2023. Orange beyond 2 usual variations, red beyond 3.
3. **Forecast.** 6 variables × 2 horizons (1 and 4 weeks) = 12 forecasts a week, each given as
   probabilities of *down / stable / up*:
   Drewry WCI Shanghai → Rotterdam and Shanghai → Genoa; transits at Suez, Bab el-Mandeb and Hormuz;
   the Cape of Good Hope's share of Suez + Cape traffic.
   The freight model reads six inputs: two past price moves on the route, two futures signals (INE EC), Brent,
   and one maritime signal, traffic at the Cape of Good Hope. The other chokepoints are monitored and, for
   three of them, forecast; they are not inputs of the freight model.
4. **Score.** Ranked probability score (RPS), compared with the historical frequencies of each class.

The six chokepoints: Malacca, Hormuz, Bab el-Mandeb, Suez, the Cape of Good Hope and Gibraltar.

## Model versions

Each change of the model gets a version, listed in [CHANGELOG.md](CHANGELOG.md). A new version is adopted
only if it beats the current one on past data, and both are then scored side by side.

- **v0.1** (frozen): freight only, tested on past data. Its record is kept in [`data/model/archive/v0.1`](data/model/archive/v0.1).
- **v0.2** (current): v0.1 plus the four traffic forecasts, trained on corrected Drewry history. First locked forecast 17 Dec 2026.
- **v0.3** (January 2027): news inputs for the traffic forecasts, adopted only if they beat v0.2.

## Backtest so far

Walk-forward test: at each date the models learn only from outcomes already known. "Gain" is how much lower
the RPS is than that of the baseline, which repeats the historical frequency of each class. This baseline is
not a forecast of "always stable"; that rule is in the `hit_no_change` column of the freight record.

| Forecast | 1 week | 4 weeks |
| --- | --- | --- |
| WCI Shanghai → Rotterdam | +31 % | +22 % |
| WCI Shanghai → Genoa | +44 % | +27 % |
| Suez transits | +15 % | +8 % |
| Bab el-Mandeb transits | +13 % | +5 % |
| Cape share | +9 % | +1 % |
| Hormuz transits | +3 % | +2 % |

Origin dates tested: freight from 15 Aug 2024 to 3 Dec 2026 at one week (121 weeks per route) and from 5 Sep 2024
to 12 Nov 2026 at four weeks (115 weeks); traffic from January 2024 (151 and 148 weeks).

**Read these scores with care.** The freight stability bands were set on data up to 2026, so partly inside the
period tested, and these tests also helped choose the method. Routes and horizons overlap: the cases are not
independent. Brent is read at the Thursday close, a few hours after the lock can open. The clean test is the
public record of locked forecasts, from 17 December 2026.

A forecast is flagged *low reliability* when its gain is under 5 %: Hormuz at both horizons (the 2026 crisis
also has no equivalent in the history), and the Cape share and Bab el-Mandeb at four weeks. No separate test
measures yet what traffic alone adds to the freight forecast.

Sources: [`champion_record_summary.csv`](data/model/champion_record_summary.csv) (version "with EC") and
[`traffic_backtest_summary.csv`](data/model/traffic_backtest_summary.csv).

## Data sources

| Role | Series | Source | Frequency | In this repository |
| --- | --- | --- | --- | --- |
| Forecast | Drewry WCI Shanghai → Rotterdam, Shanghai → Genoa (Shanghai → Los Angeles as control) | drewry.co.uk | Weekly (Thu) | **No**, see below |
| Forecast / signal | Strait transits and port calls | IMF PortWatch | Daily, updated weekly | Yes |
| Signal | INE container freight (Europe) futures, front month and curve | INE via Sina | Daily | Yes |
| Signal | Brent crude, heating oil, EUR/USD | Yahoo Finance | Daily | Yes |
| Signal | Events and articles near the routes | GDELT via Google BigQuery | Daily | Yes |
| Comparison | Odds on chokepoint markets | Polymarket, Kalshi public APIs | Hourly | Yes |
| Context | Maersk B, Hapag-Lloyd share prices | Yahoo Finance | Daily | Yes |
| Context | HARPEX charter index, bunker prices | harperpetersen.com, shipandbunker.com | Weekly / daily | Yes |

**Drewry data is not in this repository.** Drewry's World Container Index belongs to Drewry. Narrows collects it
into a private repository. The [website](https://readingthenarrows.github.io) displays the prices with credit to
Drewry, and leaves them out of its downloads. The forecast records in this repository keep our probabilities,
the outcome class and the scores, without the underlying rates.

Yahoo Finance and Sina are unofficial endpoints: the daily run fails loudly if a core source stops answering.

## Repository layout

```
config/                  model settings and news families
narrows/sources/         one module per data source
narrows/alerts.py        normal traffic and alerts per strait
narrows/model/           features and forecasting engines
scripts/collect.py       daily, hourly and backfill runs, writes data/status.json
scripts/                 backtests and model comparisons
data/clean/              tidy CSV files, one per source
data/model/              backtest scores and forecast records
.github/workflows/       automated collection and tests
```

## Run locally

```bash
pip install -r requirements.txt
python scripts/collect.py odds      # needs no credentials
python -m pytest -q tests
```

The full daily run also needs Google BigQuery credentials (`GCP_SA_KEY`, `GCP_PROJECT`) and a checkout of
the private Drewry repository in `private/` (or wherever `NARROWS_PRIVATE` points).

## Cite

If you use Narrows in research, GitHub's *Cite this repository* button gives a ready reference
([`CITATION.cff`](CITATION.cff)).

## Author

Built by **Ethan Breysse**, MSc Supply Chain (SKEMA): [LinkedIn](https://www.linkedin.com/in/ethanbreysse) · [GitHub](https://github.com/ethan-breysse)

## License

Code under the [MIT license](LICENSE). Data keeps the terms of its source: see [DATA_LICENSE.md](DATA_LICENSE.md).

*Information only. Not investment advice, and no bets are placed.*
