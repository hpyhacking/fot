# fot Requirements

This is the requirements entry point, organized around the `fot` command tree. Read the shared requirements and the command group document related to a change.

## Command map

| Command area | Requirements |
|---|---|
| Shared project behavior and data rules | [Shared requirements](requirements/shared.md) |
| `fot gnucash open`, `sync` | [GnuCash](requirements/gnucash.md) |
| `fot market update`, `record`, `backfill`, `price`, `fx-config`, `status` | [Market](requirements/market.md) |
| `fot classify`, `fot instrument classify`, `fot account classify`, `fot account list` | [Classifications](requirements/classification.md) |
| `fot instrument list`, `config`, `pending` | [Instruments](requirements/instrument.md) |
| `fot reports account-balances`, `holdings-by-account`, `financial-asset-summary`, `asset-allocation`, `consolidated-holdings`, `investment-purpose`, `liquidity-profile`, `performance` | [Portfolio](requirements/portfolio.md) |

## Top-Level Commands

Run `fot init NAME` to create a new child directory containing `config.toml`
and `database.sqlite3`. An existing directory is an error. The initial configuration
records CAD as the reporting currency and sets `gnucash.book` to `book.gnucash`
in the workspace directory. Create or save the book using GnuCash.

Run `fot migrate` inside that directory to upgrade the existing FOT database.
Both commands apply the migrations shipped with FOT through sqlite-utils.
The migrations identify the database and create the GnuCash snapshot and sync history tables. Repeating an upgrade skips migrations already applied.

Run `fot backup [--output-dir DIR]` to create one compressed ZIP containing
`config.toml` and verified SQLite snapshots of both `database.sqlite3` and the
configured GnuCash book. Workspace books retain their relative path. External
books are stored as `gnucash/<filename>`; the archived configuration is preserved
byte for byte. A missing book fails the backup. Only publish the archive after
verification, printing its path. Each run reads `[backup] directory` from `config.toml`.
It defaults to `"."` (the workspace), including in older configurations. Relative
paths resolve against the workspace. Use `--output-dir` for a one-time override.

The remaining top-level commands have not yet been specified in detail.

| Command | Intended responsibility |
|---|---|
| `fot config` | Application configuration |
| `fot status` | Application status |
| `fot restore` | Restore a workspace backup |

When defining destructive restore behavior, follow the CLI safety conventions in `AGENTS.md`, including confirmation for overwrite and explicit `--yes` support for scripted use.

## Maintenance

- Keep each command's behavior in its command group document.
- Keep cross-cutting requirements in [Shared requirements](requirements/shared.md).
- The command tree follows `AGENTS.md`. This index organizes the requirements; it does not independently settle implementation choices.
- Mark examples, proposed schemas, provider assumptions, and unresolved decisions as such. Do not treat them as confirmed behavior without verification or a decision.
