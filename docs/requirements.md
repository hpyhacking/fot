# fot Requirements

This is the requirements entry point, organized around the `fot` command tree. Read the shared requirements and the command group document related to a change.

## Command map

| Command area | Requirements |
|---|---|
| Shared project behavior and data rules | [Shared requirements](requirements/shared.md) |
| `fot gnucash sync` | [GnuCash](requirements/gnucash.md) |
| `fot market update`, `backfill`, `status` | [Market](requirements/market.md) |
| `fot instrument list`, `config`, `pending` | [Instruments](requirements/instrument.md) |
| `fot portfolio balance`, `allocation`, `performance` | [Portfolio](requirements/portfolio.md) |

## Top-Level Commands

`AGENTS.md` assigns initialization, configuration, status, and backup/restore to the top-level `fot` command. Their detailed behavior, options, and output have not yet been specified; do not infer them from the command names.

| Command | Intended responsibility |
|---|---|
| `fot init` | Initialization |
| `fot config` | Application configuration |
| `fot status` | Application status |
| `fot backup` / `fot restore` | Backup and restore |

When defining destructive restore behavior, follow the CLI safety conventions in `AGENTS.md`, including confirmation for overwrite and explicit `--yes` support for scripted use.

## Maintenance

- Keep each command's behavior in its command group document.
- Keep cross-cutting requirements in [Shared requirements](requirements/shared.md).
- The command tree follows `AGENTS.md`. This index organizes the requirements; it does not independently settle implementation choices.
- Mark examples, proposed schemas, provider assumptions, and unresolved decisions as such. Do not treat them as confirmed behavior without verification or a decision.
