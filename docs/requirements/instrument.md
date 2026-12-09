# `fot instrument` Requirements

## Instrument identity and configuration

Keep GnuCash symbols separate from provider symbols to avoid binding instrument identity to a market-data vendor. Use a local `instrument_id` to connect instrument settings and price history.

Local mappings store the stable instrument ID, optional source commodity GUID,
selector, provider, provider symbol, quote currency and automatic-update flag.
The current snapshot determines whether a mapped GnuCash commodity is active.
Manual watch instruments and FX pairs have independent local identities.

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

Use the exact `NAMESPACE:SYMBOL` or GUID printed by `fot instrument pending`:

```sh
fot instrument pending
fot instrument config "TSX:RY" --source eodhd --symbol RY.TO --currency CAD
fot instrument list
```

Use `--source manual --currency CAD` for a manually priced security quoted in CAD. The symbol is optional and automatic fetching is disabled.

Confirm the listing and its trading currency before mapping. Daily EODHD bars
do not identify their quote currency. Automatic updates are enabled by default.
Repeat the config command with `--no-auto-update` to pause. Use `--watch` with
an unowned listing to track it before purchase. Once discovered, explicitly
configure that listing to attach its GUID to the existing watch history.
Archived mappings retain history, queryable by their local ID.

## `fot instrument pending`

List synced securities missing a provider mapping.

## Identity lifecycle

- When a new investment instrument is discovered, make it visible for user configuration.
- When an instrument disappears from GnuCash, stop automatic price updates and archive its configuration while retaining settings and historical prices.
- If an apparently identical instrument is created later, verify its identity before reconnecting it to an existing local `instrument_id`.
