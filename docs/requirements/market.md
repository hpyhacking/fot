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

Check market price-data validity. List active, paused and archived mappings, quote currencies, earliest and latest saved dates, and pending securities.

## `fot market price [SELECTOR] [--date DATE]`

List every configured security and FX pair, with its latest saved observation on
or before the cutoff (default: today). Show the observation date and mark missing
quotes as `MISSING`. With a selector, report an error if it has no eligible quote.

## CLI workflow

Set the token in the workspace's `config.toml`:

```toml
[providers.eodhd]
api_token = "YOUR_EODHD_TOKEN"
```

New workspaces include an empty token field. A nonempty `EODHD_API_TOKEN`
environment variable overrides the file value. Only EODHD network requests
require the token. Apply `fot migrate` to existing workspaces for market tables.

```sh
fot market fx-config USD/CAD
fot market update
fot market status
fot market price
fot market price "TSX:RY"
fot market price USD/CAD --date 2024-03-31
fot market backfill "TSX:RY" --from 2024-01-01 --to 2024-03-31
fot report holdings-by-accounts
```

Use `fot market update SELECTOR` for one mapping. Bulk update skips archived
and paused mappings. A failing provider or listing leaves its history intact,
and other mappings continue. The command exits nonzero on partial failure.

The first update stores the latest available observation through today.
Later updates include the last saved date for the mapping to refresh that
observation and fetch intervening days. Backfill requests an inclusive range.
History is keyed by instrument ID and observation date. Each observation records
the provider, symbol, configured currency, exact decimal value and UTC fetch time.
EODHD supplies daily close and, where present, adjusted close. Holdings use close.
When correcting a symbol or currency, explicitly backfill any historical dates
that should be replaced. A price query reads local history and returns its actual
date and the most recent observation on or before the requested date.

FX pairs use BASE/QUOTE (quote units per unit of base). The default FX provider
is Bank of Canada Valet; `fot market fx-config USD/CAD --source eodhd` selects
the EODHD forex close instead. Rates are stored in a separate table and use
the same update, backfill and query commands. Availability differs by provider.
Provider access and retention rights depend on the user's subscription.

Provider implementations live in `fot.providers`. Implement the daily observation
and FX symbol methods and register the provider to add a source. The registry is
internal; an external plugin system is unnecessary.
