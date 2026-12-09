# `fot reports` Requirements

## `fot reports`

List reports by priority with continuous numbering. R0 core reports are
financial-asset-summary, asset-allocation, consolidated-holdings, investment-purpose
and liquidity-profile, in that order. R1 reconciliation reports follow in the order
account-balances, holdings-by-account. In an interactive terminal, accept a number,
clear the screen and terminal scrollback where supported, and run the selected report with its usual defaults. Enter
`q` to exit. With redirected input or output, print the list and exit.
Run a named report directly to specify dates, scopes or other options.

Each report opens with its uppercase name as the full-width title row of its
information table, followed by a separate full-width Report Information row and then
the label/value rows without column headings. A horizontal rule separates the two title rows in the terminal.

## Shared valuation rules

Reports use the configured reporting currency (CAD by default). The intended calculation is:

`CAD market value = quantity × market price × FX rate`

- CAD-denominated assets need no FX conversion.
- USD-denominated assets are converted using USD/CAD.
- Crypto should preferably be quoted in USD and then converted to CAD.
- Store original prices and FX observations separately; do not rewrite source prices into CAD.
- Use the most recent valid price and FX observations on or before the valuation date. Never use future observations.
- Show actual price and FX observation dates used.
- Valuation currency conversion must not change historical transaction costs or adjusted cost base (ACB).
- Missing prices, FX rates, or holdings data must not be silently treated as zero or hidden inside a complete-looking total. Identify missing data and make incomplete totals clear.

## `fot reports account-balances [--date DATE] [--account PATH]`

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

## `fot reports holdings-by-account [--date DATE] [--account PATH] [--details]`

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

## `fot reports financial-asset-summary [--date YYYY-MM-DD]`

Show household financial position, capital by purpose, investment deployment,
asset classes, and data quality as of the inclusive valuation date (default today).
Use the same exact valuations as holdings-by-account and the currency in
`reporting.base_currency`. Cash and currency-denominated GICs use their booked
balances. Securities use closing prices. Count each account's own postings once,
including postings made directly to a parent. Liabilities are shown with the
opposite of their ledger sign. Net financial assets equal assets less liabilities.

Exclude personal-use property, cars, or other out-of-scope account subtrees by
adding their full paths or GUIDs to the existing reporting section in config.toml:

```toml
[reporting]
base_currency = "CAD"
exclude_accounts = ["Assets:Personal property"]
```

The optional list applies to the financial summary, allocation and consolidated holdings reports. Use actual paths from
`fot account list`. An unknown or ambiguous entry is an error. A real-estate
fund remains a financial asset when its account is within scope.

Resolve account overrides, asset defaults, and inherited investment purposes
on the valuation date. Show all four purposes. Show nonzero asset classes
and always retain Unclassified. Both breakdowns use total financial assets as
their denominator. Distribute rounding differences across groups so displayed
amounts reconcile to the total. Investable assets combine investment and
pending investment. Both deployment ratios use this pool; a zero denominator
displays N/A.

Data quality counts nonzero account positions. When issues exist, follow the counts
with a Data Quality Sources table. Each counted position lists its account path,
unit and specific issue, including the quote symbol and observation date for stale
prices, the required pair for missing FX, or the affected classification fields. Missing prices or required
exchange rates make affected amounts incomplete and dependent weights unavailable.
Classification gaps still contribute to the totals. An older available quote
is used and flagged stale if a more recent trading session was expected by the
valuation date (end of day). Crypto trades daily. TSX, TSXV and US listings use
regular exchange holidays; other venues use weekdays. Exceptional exchange
closures are outside these calendars. Last Synced At describes the imported
snapshot, including when reporting on a historical date. Dates use YYYY-MM-DD.
Generation and sync timestamps use local time with seconds and a UTC offset.

## `fot reports asset-allocation [--scope all|investable|invested] [--date YYYY-MM-DD]`

Show asset class, market value in the reporting currency, and weight across accounts.
The default scope includes all financial assets. Investable includes investment
and pending investment. Invested includes investment only. Calculate percentages
against the selected scope, showing N/A for zero or incomplete denominators.
The Allocation by Purpose cross-tab always includes all financial assets and totals
each class and purpose. Use the same snapshot, account exclusions, effective
classifications and rounded all-asset breakdowns as Financial Asset Summary.
Exclude liabilities. Mark the report incomplete if any included asset in the
cross-tab lacks a valuation. Complete portions can still show their own totals.

## `fot reports consolidated-holdings [--date YYYY-MM-DD] [--scope all|investable|invested] [--details]`

Use the same asset scope, effective classifications and report-currency valuations
as the asset allocation report. Within each asset class, combine quantities by GnuCash commodity
GUID. For currency-denominated GICs and bonds, use the account GUID as the contract
identifier (one contract per account). Show recorded instrument types, native
closing price and date, report-currency value, and weight in the selected scope.
Ledger-valued cash and deposits have no market quote date. Hide net-zero quantities.
Sort holdings within each class by descending value, with unavailable valuations
last. Show class subtotals and the overall total. With `--details`, show the source
accounts, quantities and values for each consolidated holding.

## `fot reports investment-purpose [--date YYYY-MM-DD] [--details]`

Use all in-scope financial assets and the configured reporting currency. Show
all four investment purposes with their value and weight relative to all assets,
using the effective purpose on the valuation date. Unassigned assets count as
Unallocated. Within each purpose, consolidate by asset class and holding identity
using the consolidated holdings rules. Order holdings by descending value and
show their weights relative to the purpose subtotal. The optional account details
show only the contributing accounts for that purpose. Missing valuations mark the
affected totals incomplete. A zero or incomplete denominator yields N/A.
Pending Investment describes allocation intent and carries no liquidity assumption.

## `fot reports liquidity-profile [--date YYYY-MM-DD] [--details]`

Use the shared financial asset snapshot, reporting currency and exclusions.
Show all six effective account liquidity types, with unset accounts in Unknown.
Summary weights use total financial assets. Cross-tabulate liquidity by investment
purpose with row and column totals. Deployable Capital breaks down pending
investment only. Its potential upper bound is immediate + marketable + redeemable
pending investment, before settlement, redemption, account restrictions, taxes,
fees and outstanding obligations. The report proceeds directly from the potential
deployable capital total to holdings by liquidity. Maturity does not change the liquidity assignment.

Order Locked holdings by ascending maturity date, with undated holdings last.
Within each date and in other liquidity groups, sort by descending market value.
Preserve asset class, instrument identity, purpose and maturity date when merging.
Holding weights use the liquidity subtotal. Show contributing accounts with
`--details`. Mark affected cells and aggregates incomplete for missing prices or
FX; unknown or zero denominators yield N/A.

## `fot reports performance`

Provide investment return analysis. Intended measures include:

- Realized and unrealized P&L
- Dividend and interest income
- Time-weighted and money-weighted returns (TWRR and MWRR)
- Drawdown
- Benchmark comparison

The cash-flow classification and return calculation conventions remain unresolved and must be decided before implementing results that depend on them.

## Unresolved valuation decisions

- Valuation rules for structured notes remain to be defined.
- Verify market-data and FX source coverage before presenting a complete portfolio total.
