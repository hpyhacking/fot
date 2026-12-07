# `fot market` Requirements

## `fot market update`

Update configured market data, primarily daily end-of-day prices. EODHD Historical All-World is the intended provider, subject to verified coverage, licensing, and retention terms.

- Stocks, ETFs, crypto, and FX: update through an API when supported and configured.
- Mutual funds: handle according to verified provider coverage.
- GICs: valuation may be locally calculated or manually supplied; rules remain to be defined.
- Cash and savings: use balances from accounting data.
- Structured notes: use RBC-provided valuations through a process to be defined.
- Build the update list dynamically from active instruments with automatic updates enabled and a configured provider symbol.
- Do not maintain a hard-coded update list. Allow instruments to be tracked before purchase.
- Fetch a quote only once when an instrument appears in multiple accounts.
- Update history incrementally from the last valid observation. Use a unique key and upsert behavior to avoid duplicates.
- Preserve provider quote currency and source observation dates.

FX observations are stored separately from market prices. Bank of Canada Valet is the preferred source for Canadian tax-reference FX rates. See [Portfolio requirements](portfolio.md) for valuation and observation-date rules.

## `fot market backfill SYMBOL`

Backfill historical market prices for the selected configured instrument. Retain existing history and avoid duplicate observations. The available start date depends on verified provider coverage and licensing.

## `fot market status`

Check market price-data validity. Exact status fields, thresholds, and output format remain to be specified; do not infer freshness rules that are not defined.

## Proposed price record

A `market_prices` record may contain:

- `instrument_id`, `price_date`
- `open`, `high`, `low`, `close`, `adjusted_close`, `volume`
- Original quote `currency`
- Data `source` and `fetched_at`

Use close for market-value calculations and adjusted close for historical return analysis where appropriate. The record layout is a proposal.

## Unresolved provider decisions

- Verify EODHD coverage for instruments actually held.
- Verify data licensing and long-term historical-data retention terms before relying on the service.
