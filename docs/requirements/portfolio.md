# `fot portfolio` Requirements

## Shared valuation rules

Reports use CAD as the base currency. The intended calculation is:

`CAD market value = quantity × market price × FX rate`

- CAD-denominated assets need no FX conversion.
- USD-denominated assets are converted using USD/CAD.
- Crypto should preferably be quoted in USD and then converted to CAD.
- Store original prices and FX observations separately; do not rewrite source prices into CAD.
- Use the most recent valid price and FX observations on or before the valuation date. Never use future observations.
- Show actual price and FX observation dates used.
- Valuation currency conversion must not change historical transaction costs or adjusted cost base (ACB).
- Missing prices, FX rates, or holdings data must not be silently treated as zero or hidden inside a complete-looking total. Identify missing data and make incomplete totals clear.

## `fot portfolio balance [--date DATE]`

Show portfolio valuation for the current date or requested historical date. For a historical valuation, use holdings as of that date and prices and FX observations from that date or earlier.

## `fot portfolio allocation`

Show asset allocation calculated from holdings and valuation data. Do not store allocation redundantly.

## `fot portfolio performance`

Provide investment return analysis. Intended measures include:

- Realized and unrealized P&L
- Dividend and interest income
- Time-weighted and money-weighted returns (TWRR and MWRR)
- Drawdown
- Benchmark comparison

The cash-flow classification and return calculation conventions remain unresolved and must be decided before implementing results that depend on them.

## Unresolved valuation decisions

- Valuation rules for GICs and structured notes remain to be defined.
- Verify market-data and FX source coverage before presenting a complete portfolio total.
