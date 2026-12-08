# Family Office Tools: Agent Guide

## Project Overview

Family Office Tools (FOT) is a lightweight Python CLI for accounting
imports, market data, portfolio valuation, and investment analysis.

- Project directory: family-office-tools.
- Python package and CLI entry point: fot.
- Reporting base currency: CAD.

Read docs/requirements.md before changing business behavior.
Do not treat proposed designs or unresolved questions as confirmed decisions.

## Scope and Technology

- GnuCash is the sole accounting source of truth.
- All accounting additions, corrections, and deletions happen in GnuCash.
- Use Python and SQLite.
- Target CPython 3.13 and later. Keep the minimum supported version in
  `requires-python` and the development interpreter series in `.python-version`.
- Use uv to install the project interpreter, manage the local `.venv`, and
  resolve dependencies. Commit `uv.lock` for reproducible environments.
- Declare application dependencies and tool configuration in `pyproject.toml`.
  Put development tools in the `dev` dependency group; add runtime dependencies
  only when justified by implementation needs.
- Use Ruff for formatting and linting, and pytest as the test runner.
- Imported accounting data is rebuildable. Local configuration, manual
  valuations, and historical market data must be preserved and backed up.
- Do not introduce an ORM, web framework, background service, scheduler,
  or plugin system without a concrete requirement.

## Code Organization

- Use one Python package with a unified fot command.
- Place application code in src/fot and create modules as needed.
- Top-level commands handle initialization, database migration, configuration, status,
  and backup/restore.
- Business command groups are gnucash, market, instrument, account, and report.
- Share necessary code without adding forwarding-only layers.
- Keep CLI handlers thin: parse inputs, call business functions,
  and present results.
- Business functions return data and do not depend on CLI argument objects.

## Coding Principles

- Implement confirmed requirements only.
- Prefer simple functions and modules.
- Use classes for meaningful state or resource ownership.
- Use dataclasses when structured data benefits from them.
- Minimize necessary code while preserving readability.
- Allow small duplication until a useful shared abstraction becomes clear.
- Prefer the standard library when sufficient.
- Add dependencies when they reduce overall implementation and
  maintenance complexity.
- Do not reimplement existing tools merely to avoid dependencies.
- Use snake_case for functions and variables, PascalCase for classes,
  and UPPER_CASE for constants.
- Start with Ruff defaults rather than a large custom rule set.
- Annotate parameters and return values of main functions.
- Avoid redundant annotations and lengthy docstrings for obvious code.
- Comments explain business reasons, units, and unusual decisions.
- Catch exceptions only when recovery or useful context is possible.
- Never use bare exception handlers or silently swallow failures.
- Keep changes focused and avoid unrelated refactoring.
- Use English for identifiers, comments, docstrings, CLI output, errors,
  logs, test descriptions, documentation, and configuration explanations.
- Chinese is reserved for AI conversations. Preserve user input and
  external data in their original language, including data fixtures.

## CLI Conventions

- Use fot <group> <action> for business commands.
- Provide --help.
- Choose an established CLI parsing library based on actual command
  complexity and implementation simplicity. Do not write a custom parser.
- Render all structured terminal results with Rich using the shared table
  style in `src/fot/table.py`. Follow `fot report holdings-by-accounts` for
  horizontal rules (Rich box.HORIZONTALS), uppercase headers, left-aligned titles, right-aligned
  numeric values and separated bold totals. Keep narrow results tabular.
  Preserve machine-readable output when stdout is redirected.
- Write results to stdout and errors or progress to stderr.
- Return zero on success and nonzero on failure.
- Display concise expected errors and retain tracebacks in debug mode.
- Queries must not prompt.
- Destructive operations, such as overwrite restore, require confirmation.
  Support explicit --yes for scripted use.
- Never print credentials in configuration displays, errors, or logs.

## Data Integrity

- Access GnuCash read-only. Never modify the source book.
- Preserve original accounting precision.
- Store financial amounts and quantities exactly. Use exact numeric
  representations for basic accounting and valuation calculations,
  with explicit rounding where required.
- Analytical algorithms, such as return calculations and numerical
  solvers, may use floating-point arithmetic when appropriate to their
  precision requirements.
- Keep analytical approximations separate from authoritative amounts
  and quantities.
- Keep each schema migration in its own numbered module under src/fot/migrations.
  Append new migrations to the registry in order. Preserve released migration
  names and bodies; make corrections in a new migration.
- Treat migration history as append-only once a migration has been applied to
  a persistent workspace: never edit, rename, remove, or reorder that migration.
  For each new migration, verify that upgrading a prior database preserves its
  data, produces the same schema as a fresh initialization, and is safe to repeat.
- Use parameterized SQL and transactions for related writes.
- Make synchronization atomic and idempotent.
- A failed sync must preserve the last valid snapshot.
- Never overwrite or cascade-delete local settings or market history
  when replacing imported accounting data.
- Separate GnuCash identifiers, local instrument identifiers,
  and provider symbols.
- Historical valuations use holdings on the requested date and prices
  and FX observations from that date or earlier.
- Never use future observations.
- Show actual price and FX dates.
- Never silently substitute zero for missing data or present an
  incomplete total as a complete portfolio value.
- Preserve original quote currencies and historical transaction costs.

## Development and Verification

- Install the selected Python with `uv python install 3.13`.
- Resolve dependencies with `uv lock` and commit the resulting `uv.lock`.
- Synchronize the local environment from the lockfile with `uv sync`.
- Format with `uv run ruff format .` and lint with `uv run ruff check .`.
- Run tests with `uv run pytest` once tests are present.

- Read applicable instructions and relevant code before editing.
- Resolve routine implementation details simply.
- Ask when a missing business decision materially affects correctness
  or scope.
- Test important behavior: financial calculations, date boundaries,
  rollback, repeated sync, and preservation of local data.
- Use temporary SQLite databases for database tests.
- Never use a live financial book as a writable test fixture.
- Do not write tests that merely mirror trivial implementation details
  or pursue coverage percentages.
- Run checks relevant to the change.
- Report what changed, what was verified, and remaining limitations.
- Never claim checks that were not run.
- Record actual installation, lint, and test commands here once configured.
  Keep them current; do not present planned commands as available.

## References

- Python principles: https://peps.python.org/pep-0020/
- Python style: https://peps.python.org/pep-0008/
- CLI conventions: https://clig.dev/
