# `fot gnucash` Requirements

## `fot gnucash sync`

Synchronize a full snapshot from GnuCash. Do not build a complex incremental accounting sync.

Expected sequence:

1. Read the complete GnuCash book in read-only mode.
2. Parse the data and validate its completeness and integrity.
3. Begin a SQLite transaction.
4. Delete existing rows from the imported accounting tables (`commodities`, `accounts`, `transactions`, and `splits`); do not drop their tables.
5. Import the new snapshot.
6. Reconcile instrument associations and archive status.
7. Commit on success; roll back on failure.

The snapshot should account for additions, edits, and deletions made in GnuCash. A failed sync must preserve the last valid snapshot. Replacing imported data must not overwrite or cascade-delete local settings, manual valuations, or market history.

Use GnuCash GUIDs to identify source records. Use a separate local `instrument_id` to associate market history with an instrument over time. See [Instrument requirements](instrument.md).

## Proposed imported tables

- `commodities`: GnuCash investment commodity definitions.
- `accounts`: GnuCash account structure.
- `transactions`: GnuCash transactions.
- `splits`: GnuCash transaction entries.

The schema is proposed and must fit the actual GnuCash source format.

## Unresolved input decision

The source GnuCash book format (XML or SQLite) is not yet confirmed. Verify the actual format before choosing the reader implementation.
