# `fot instrument` Requirements

## Instrument identity and configuration

Keep GnuCash symbols separate from provider symbols to avoid binding instrument identity to a market-data vendor. Use a local `instrument_id` to connect instrument settings and price history.

A proposed `instrument_settings` record may include:

- `instrument_id`
- `commodity_guid`
- `price_source`
- `price_symbol`
- `quote_currency`
- `auto_update`
- `active`
- `first_seen_at`
- `last_seen_at`
- `archived_at`

Illustrative mappings only; they are not a complete or verified provider coverage list:

| Instrument | Example GnuCash symbol | Example EODHD symbol |
|---|---|---|
| Canadian stock | `RY` | `RY.TO` |
| Canadian ETF | `XEQT` | `XEQT.TO` |
| US ETF | `VOO` | `VOO.US` |
| Bitcoin | `BTC` | `BTC-USD.CC` |
| Ethereum | `ETH` | `ETH-USD.CC` |
| FX pair | `USD/CAD` | `USDCAD.FOREX` |

## `fot instrument list`

List configured and discovered instruments, including their local identity and relevant quote configuration.

## `fot instrument config SYMBOL`

Configure an instrument's price source, provider symbol, quote currency, and automatic update behavior as applicable. Exact prompts and options remain to be specified.

## `fot instrument pending`

Show discovered investment instruments that need price-source or provider-symbol configuration.

## Identity lifecycle

- When a new investment instrument is discovered, make it visible for user configuration.
- When an instrument disappears from GnuCash, stop automatic price updates and archive its configuration while retaining settings and historical prices.
- If an apparently identical instrument is created later, verify its identity before reconnecting it to an existing local `instrument_id`.
