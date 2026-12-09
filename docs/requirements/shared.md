# Shared Project Requirements

## Purpose and scope

fot is a lightweight command-line application for personal investment portfolio management. It should support accounting data synchronization, market data updates, current and historical valuation, asset allocation, and investment return analysis.

The portfolio is on the scale of tens of millions of CAD, with CAD as the reporting base currency. The primary institutions are RBC Private Banking, RBC Dominion Securities (DS), and RBC Direct Investing (DI). Supported investments may include stocks, ETFs, crypto, GICs, cash, savings, mutual funds, and structured notes. The system is for long-term investment management, not high-frequency trading.

## Technology direction and boundaries

- Implement the application in Python with SQLite as its local analytical database.
- Provide a command-line interface.
- Use GnuCash as the accounting system and sole source of truth for accounting data.
- EODHD Historical All-World is the intended market data provider.
- Bank of Canada Valet API is the preferred source for tax-reference FX rates.
- Keep the system lightweight. A web framework, ORM, background service, and complex scheduling system are outside the current scope.
- Provider choices describe the current direction and depend on verified coverage, licensing, and technical fit.

### GnuCash owns accounting data

GnuCash is authoritative for accounts, investment commodity definitions, transactions and splits, holdings quantities, cash balances, and historical transaction costs. Accounting additions, corrections, and deletions happen in GnuCash. The application accesses the source book read-only.

### SQLite owns analytical data

SQLite is a rebuildable analytical database, not a second accounting ledger. Imported accounting snapshots may be rebuilt. Locally maintained configuration, manual valuations, and historical market data are independent data and must be preserved and backed up.

## Proposed analytical data model

| Table | Purpose | Expected update approach |
|---|---|---|
| `gnucash_commodities` | Imported GnuCash investment commodity definitions | Full snapshot |
| `gnucash_accounts` | Imported GnuCash account structure | Full snapshot |
| `gnucash_transactions` | Imported GnuCash transactions | Full snapshot |
| `gnucash_slots` | Imported GnuCash object attributes | Full snapshot |
| `gnucash_splits` | Imported GnuCash transaction entries | Full snapshot |
| `instrument_settings` | Local instrument identity and market-data settings | Persist locally |
| `market_prices` | Historical market prices | Incremental updates |
| `fx_rates` | Historical exchange rates | Incremental updates |
| `fot_sync_logs` | Synchronization history | Append records |
| `fot_sync_log_tables` | Per-table imported row counts | Append with successful sync |

This is a starting proposal, not a fixed schema. Holdings, balances, market values, and allocation should be calculated dynamically through SQL views or Python rather than stored redundantly.

## Shared data integrity rules

- Preserve GnuCash's original precision for accounting quantities and amounts.
- Do not use binary floating point for authoritative financial amounts and quantities. Use exact representations for basic accounting and valuation calculations, with explicit rounding where required.
- Analytical algorithms may use approximate numeric methods when their precision requirements allow it. Keep analytical approximations separate from authoritative amounts and quantities.
- Use parameterized SQL and transactions for related writes.
- Preserve local configuration, manual valuations, and market history when replacing imported accounting data.
- Separate GnuCash identifiers, local instrument identifiers, and provider symbols.
- Never silently substitute zero for missing data or present an incomplete total as complete.

Terminal result tables place the section title in a full-width first row, aligned
with the first column and separated from the column headings by a horizontal rule.

## Design principles

- Keep it simple.
- Maintain one accounting source of truth.
- Keep synchronization atomic and idempotent.
- Preserve data integrity and historical data.
- Keep provider symbols separate from local instrument identity.
- Avoid overengineering.

## Proposed delivery order

This order is a proposal. Prioritize accounting synchronization and market data before expanding portfolio analytics.

1. Accounting sync: SQLite schema, read-only GnuCash reader, atomic full snapshot sync, instrument configuration.
2. Market data: provider client, symbol mapping, incremental price history, FX updates.
3. Portfolio valuation: current holdings, account balances, CAD valuation, historical valuation, allocation.
4. Portfolio analytics: realized and unrealized P&L, dividend and interest income, TWRR, MWRR, drawdown, and benchmark comparison.
