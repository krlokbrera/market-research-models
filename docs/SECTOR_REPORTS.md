# Weekly sector ETF research

The starting universe contains 13 UCITS ETF representatives. Six baseline
sectors are observed in every edition: digital security/cyber, industrials,
healthcare/pharma, financials, energy and semiconductors. Baseline means permanent
comparison, not a mandatory investment. Other sectors may enter or leave the
highlighted watchlist: utilities, materials, staples, discretionary consumption,
communications, broad technology and listed real estate.

Review coverage weekly, using a stable broad taxonomy rather than adding only
recent winners. Verify issuer documents, ISIN, trading currency, UCITS status,
TER, liquidity and broker availability. LOCK covers digital security broadly;
WHEA covers healthcare broadly. Technology and semiconductors overlap. SMH.L is
the London UCITS line, not the US fund. The configuration is not an exhaustive
fund list and does not assert suitability for an investor.

## Local execution

Install Python 3.11+ and the package. Reporting dependencies are optional.

    python -m pip install -e ".[reports]"
    python -m market_models.sectors --prices private/eur_adjusted.csv --config config/sectors.json --asof YYYY-MM-DD --output outputs --pdf --georgia-dir C:/Windows/Fonts

Use today's date as the exclusive cutoff and complete adjusted daily closes
converted consistently to EUR. CSV schema: date,IWDA.L,<configured ETF tickers>.
The benchmark and at least two sector ETFs are required, with at least 253
complete common observations. Missing configured columns are explicitly recorded
in metadata.json; never present a partial sample as all 13 sectors. Missing
cells, duplicates, invalid prices, stale prices and gaps exceeding seven days
fail. No ETF prices are imputed. This basic gap check is not a full exchange
calendar validator. Investigate holidays, corporate actions and FX alignment.

Record the data provider, adjustment convention and FX source privately. The
program cannot prove input authenticity or infer the economic currency from the
CSV. An EUR trading line does not eliminate underlying foreign-currency risk.

## Score and selection

Three/six months mean 63/126 common observation intervals. Volatility uses the
last 63 returns and sqrt(252) annualization. One-year maximum drawdown uses the
last 253 prices. The relative score weights are 35% relative 3m return, 25%
relative 6m return, 20% low volatility and 20% low drawdown. Each component
uses (average rank - 1)/(sector count - 1). Ties receive average ranks. Scores
depend on the universe and are not calibrated probabilities or valuations.

An entry requires score >=60, positive 3m return, positive 3m return relative to
IWDA and price above its 200-observation moving average. Retain previously
selected sectors while they meet the trend filter and score >=40; fill remaining
places with eligible entrants. Maximum three candidates, with no forced picks.
Incumbents may therefore remain ahead of new higher-score candidates; this
deliberate hysteresis reduces marginal turnover and is not an optimized rule.
A broken trend filter or score below 40 removes an incumbent at the weekly review.

Pass --previous path/to/selection.json from the preceding weekly decision.
Without it, this is an initial screen, not evidence of an entry from a prior
portfolio. The state records selected tickers, last close and ranked universe;
an identical close holds the prior decision and a regressing close is rejected. The legacy JSON ticker-list format is also
accepted for compatibility, with no timestamp check available. Keep state private.

Review the full universe on Monday; Thursday refreshes evidence and risks without
forcing a second weekly rotation or replacing Monday's decision state. Show
entered/exited/retained/initial names and reasons. An exclusion caused by missing
data is a data issue, not an economic sell signal. Disclose changes of universe
and compare raw relative returns as well as scores. Historical tests need
point-in-time universes and delisted products where possible to limit survivorship bias.

## Outputs and privacy

Each execution creates a new directory with screen.csv, selection.json,
changes.json and metadata.json. Metadata records coverage, exclusions, cutoff
and an input hash without publishing the input path. --pdf adds two chart PNGs
and a two-page quantitative appendix. Georgia is embedded when supplied locally;
without --georgia-dir the appendix falls back to Times. Font files are not published.

The appendix needs current editorial sources, issuer verification, theses, risks,
invalidation conditions and separate crypto analysis before use as a newsletter.
Use the local composer described in [NEWSLETTER.md](NEWSLETTER.md) for the full
editorial PDF and newsletter HTML, including the same ten sections and the
Monday-anchored 14-day earnings calendar. The sector PDF remains a quantitative
appendix. It is independent of older momentum/Ridge backtest signals. Adjusted prices
already reflect fund expenses; do not subtract TER a second time. Transaction
costs, spreads, FX, taxes and suitability require separate assessment.

Keep inputs, raw data, results, PDFs, charts, editorial briefs, recipient addresses,
selection state and credentials outside the public repository. The code makes no
network calls, sends no email, and places no investment orders.

## Decision and review in version 0.2

For a weekly decision, supply the last verified state and the latest complete
session from the relevant trading calendar. Replace the two date placeholders.

    python -m market_models.sectors --prices private/eur.csv --config config/sectors.json --asof YYYY-MM-DD --previous private/selection.json --expected-close YYYY-MM-DD --charts

Add `--review` for Thursday. This option requires a dated state. It refreshes
the ranking and figures without changing the saved selection, even if an ETF
fails the trend test. Use `--charts` for just the two newsletter figures or
`--pdf` for those figures plus the quantitative appendix. The relative-strength
chart is sorted by total score. Explain [C] (weekly selection) and * (baseline)
in its caption. The second chart rebases 127 common closes to 100 and includes
the benchmark. Mention any missing candidate separately.

Only persist a new weekly state if `metadata.json` reports `rotation_allowed`
and an independent check confirms the expected session, data and universe.
The program never writes back to the input document. With `--review`, an
identical close, a missing configured sector or previous candidate, or an observed
close before `--expected-close`, `hold_reasons` explains why the decision is
frozen. A dated prior selection is copied unchanged. With no dated prior state,
a blocked run can only describe coverage and must never establish a new baseline.
The optional expected date cannot be inferred from the last CSV row or a generic
weekday calendar. Without this input the program cannot detect a missing session
within the seven-day staleness limit.

Use `metadata.last_close` for the latest evidence and `decision_close` for the
weekly selection. `watch` and `unavailable` are monitoring and coverage statuses.
`window_starts` records the observation at the beginning of each return window.
`above_ma200` and `eligible_sectors` in the metadata measure breadth.
In screen.csv, `ma200_gap` and `relative_21` are fractions. `eligible_last_5`
counts the most recent five closes passing all three trend conditions, including
the latest. These diagnostics leave the score and entry/retention rules unchanged.

For historical simulations on the sector panel use `config/ucits.json`.
It names IWDA.L as the buy-and-hold reference. The reference is also an eligible
asset in the momentum, Ridge and equal-weight portfolios. The weekly screen
excludes it from the sector ranks. The simulations do not reconstruct the weekly
screen or the deals of any investor.
