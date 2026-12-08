# `fot report` Requirements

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

## `fot report balance [--date DATE] [--account PATH]`

Read the last successful accounting snapshot. Report asset and liability accounts
in their own currencies or security units, through the specified posting date
(inclusive, default today). Use exact split quantities with their ledger signs.
Display each account's own balance, including zero balances for accounts with a
unit. Hide a placeholder row only when its own balance on the report date is zero.
Evaluate descendants independently. Include nonzero placeholder balances in subtotals. In the terminal, display the top-level account
and remaining path under one ACCOUNT heading, as in the holdings report.
Export the two path components as separate fields.
Subtotal assets and liabilities separately by commodity. Exclude trading,
income, expense, equity and template accounts. An optional full, colon-separated
account path restricts the report to that account and its descendants.
This reconciliation report does not require prices or exchange rates.

## `fot report holdings-by-accounts [--date DATE] [--account PATH] [--details]`

Read nonzero native-unit balances and local closing prices through the cutoff
in the same SQLite snapshot. Report the security quantity, observation date
and market value in its original quote currency. Cash shows its native amount.
Split the account path at its first colon. Show the top-level account and the
remaining path in separate columns, using an em dash for an empty remainder.
Show the unit, quantity and native market value in the summary. Include the price,
quote currency, FX rate and observation dates in a second table with `--details`.
Terminal tables use uppercase column headings with a shared ACCOUNT heading
for both path components. Tab-separated exports label the two fields individually.
Also show the value in `reporting.base_currency` from `config.toml` (default CAD).
Use the latest direct quote-to-base FX rate through the cutoff and show its
rate and observation date. Display monetary values rounded half to even using
the decimal precision of the book currency, defaulting to two decimal places.
Group thousands with commas in terminal market values and totals. Keep exported
amounts free of grouping separators. Perform the conversion before rounding. Flag missing prices and FX rates explicitly.
Sum the unrounded reporting-currency values for the selected date and account
scope, then round the total for display. If any holding lacks a valuation,
show INCOMPLETE and the number of missing valuations in the total line.

## `fot report allocation`

Show asset allocation calculated from holdings and valuation data. Do not store allocation redundantly.

## `fot report performance`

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
