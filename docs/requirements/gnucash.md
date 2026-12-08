# `fot gnucash` Requirements

## `fot gnucash open`

On macOS, open the book specified by `[gnucash] book` in the current directory's
`config.toml`. Resolve relative paths against that directory. Report an error if
the configured book is missing. Without a configured book, launch the application.

Use the workspace command `fot backup` to include the configured SQLite book in a ZIP backup.

## `fot gnucash sync`

Synchronize a full snapshot from GnuCash. Do not build a complex incremental accounting sync.

Expected sequence:

1. Read the complete GnuCash book in read-only mode.
2. Parse the data and validate its completeness and integrity.
3. Begin a SQLite transaction.
4. Delete existing rows from the imported accounting tables (`gnucash_commodities`, `gnucash_accounts`, `gnucash_transactions`, `gnucash_splits`, and `gnucash_slots`); do not drop their tables.
5. Import the new snapshot.
6. Reconcile instrument associations and archive status.
7. Commit on success; roll back on failure.

The snapshot should account for additions, edits, and deletions made in GnuCash. A failed sync must preserve the last valid snapshot. Replacing imported data must not overwrite or cascade-delete local settings, manual valuations, or market history.

Use GnuCash GUIDs to identify source records. Use a separate local `instrument_id` to associate market history with an instrument over time. See [Instrument requirements](instrument.md).

## Snapshot tables

The full snapshot covers five tables: `gnucash_commodities`, `gnucash_accounts`,
`gnucash_transactions`, `gnucash_splits`, and `gnucash_slots`. Include currencies, securities, the account
hierarchy, and every split of each transaction.

### Snapshot columns

| Table | Primary key | Other columns |
|---|---|---|
| `gnucash_commodities` | `guid` | `namespace`, `mnemonic`, `fullname`, `cusip`, `fraction`, `quote_flag`, `quote_source`, `quote_tz` |
| `gnucash_accounts` | `guid` | `name`, `account_type`, `commodity_guid`, `commodity_scu`, `non_std_scu`, `parent_guid`, `code`, `description`, `hidden`, `placeholder` |
| `gnucash_transactions` | `guid` | `currency_guid`, `num`, `post_date`, `enter_date`, `description` |
| `gnucash_splits` | `guid` | `tx_guid`, `account_guid`, `memo`, `action`, `reconcile_state`, `reconcile_date`, `value_num`, `value_denom`, `quantity_num`, `quantity_denom`, `lot_guid` |
| `gnucash_slots` | `id` | `obj_guid`, `name`, `slot_type`, `int64_val`, `string_val`, `double_val`, `timespec_val`, `guid_val`, `numeric_val_num`, `numeric_val_denom`, `gdate_val` |

Import all slot rows, including nested values and objects outside the other snapshot tables. Preserve source slot IDs and nullable values.

Use text for identifiers and labels, and preserve original timestamp text and nulls.
Account parents reference accounts; the root has no parent. Accounts without
a commodity may have a null commodity reference. Transaction currencies
reference commodities. Each split references a transaction and an account.
Store fractions and numeric components as integers. Preserve the source
numerators and denominators, with nonzero denominators.

The SQLite reader preserves source GUIDs and all source columns. Unknown or missing source columns
fail the sync. Existing snapshots need a sync after migration 003 to fill the
new fields and recover full timestamps.

### Local sync history

Append one row to `fot_sync_logs` for each completed attempt. Store the integer
primary key `id`, UTC timestamps `started_at` and `finished_at`, `status`
(success or failed), and a credential-free `error_message` on failure.

For successful imports, append one row to `fot_sync_log_tables` per snapshot
table, including tables with zero rows. The primary key is (`sync_id`,
`table_name`), with a nonnegative integer `row_count`. Commit both the success
log and its counts with the snapshot. On failure, roll back and record the
failed attempt separately. Preserve both history tables across snapshots.

## Supported input

The first reader supports local SQLite3 books configured by `gnucash.book`.
It checks the file header and reads the five source tables in one read-only
transaction. For an XML book, use GnuCash Save As to create a SQLite3 copy
and configure the path to the book used for ongoing accounting.
