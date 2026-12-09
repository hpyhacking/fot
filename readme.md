# fot

`fot` is a command-line tool for household portfolios recorded in GnuCash. It reads a GnuCash book into a local SQLite workspace, combines account holdings with prices and exchange rates, and reports on financial position, allocation and liquidity. Continue recording transactions in GnuCash and sync them when you want to refresh your reports.

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). `fot` requires Python 3.13 or later. To install from a downloaded wheel, run the following in the download directory, substituting the filename you received.

```sh
uv tool install --python 3.13 ./fot-0.1.0-py3-none-any.whl
fot --help
```

From a source checkout, use `uv tool install --python 3.13 .` instead. If your shell cannot find `fot`, run `uv tool update-shell` and reopen your terminal.

## From a GnuCash book to your first report

1. Create a workspace and enter it. Run subsequent workspace commands from this directory.

   ```sh
   fot init my-finances
   cd my-finances
   ```

2. Open the generated `config.toml`. Set `book` under `[gnucash]` to the path of your existing **SQLite3** book. The default is `book.gnucash` inside the workspace. For an XML book, use **Save As** in GnuCash and select SQLite3. Set `base_currency` under `[reporting]` if you want a reporting currency other than CAD.

3. Import the saved book and check the balances in their original units.

   ```sh
   fot gnucash sync
   fot reports account-balances
   ```

4. Run `fot classify` to open the local browser editor for asset class, instrument type, investment purpose, liquidity and account maturity dates. Run `fot reports` to choose a report, or open one directly.

   ```sh
   fot reports financial-asset-summary
   fot reports liquidity-profile --details
   ```

## Prices and exchange rates

Run `fot instrument pending` to see synced securities that need a price source. For automatic prices, enter your EODHD token under `[providers.eodhd]` as `api_token` in `config.toml`. The example below maps a Canadian ETF and adds a USD-to-CAD rate from the Bank of Canada for a workspace reporting in CAD. Substitute a security from your own book.

```sh
fot instrument config "TSX:XEQT" --source eodhd --symbol XEQT.TO --currency CAD
fot market fx-config USD/CAD
fot market update
fot market price
```

For a manually priced fund, configure its quote currency once. Then record either its unit price or the total value held in one account. For a total, `fot` uses the synced units in that exact account on the price date to calculate the unit price. Use the account path printed by `fot account list`.

```sh
fot instrument config "FUND:EXAMPLE" --source manual --currency CAD
fot market record "FUND:EXAMPLE" --price 12.45 --date 2025-03-28
fot market record --account "Assets:Broker:Fund" --total 12500 --date 2025-03-31
```

Reports use the latest eligible observations on or before the valuation date. The financial asset summary lists missing prices and FX rates so you can identify incomplete valuations.

## Back up and upgrade

Run `fot backup` inside the workspace to create a ZIP containing the `fot` database, configuration and GnuCash book. Choose the destination with `directory` under `[backup]` in `config.toml`. The archive includes financial data and any API token stored in the configuration.

After installing a new version, run `fot migrate` inside each existing workspace to apply database updates.

## Development and distribution

From the repository root, install the locked dependencies, run the checks and build a distributable wheel.

```sh
uv sync --locked
uv run ruff check .
uv run pytest
uv build --wheel
```

The wheel is written to `dist/`. See the [command requirements](docs/requirements.md) for report definitions, configuration options and data rules.
