import sys
import tomllib
from dataclasses import dataclass
from datetime import date, datetime
from fractions import Fraction
from pathlib import Path

from . import classification, market
from .portfolio import LIABILITIES, account_hierarchy
from .table import report_information, table
from .trading_calendar import stale_price
from .valuation import Valuation, currency_places, reporting_currency, valuations

SCOPES = {
    "all": ("All Assets", tuple(classification.INVESTMENT_PURPOSES)),
    "investable": ("Investable Assets", ("investment", "pending_investment")),
    "invested": ("Invested Assets", ("investment",)),
}


@dataclass
class Amount:
    value: Fraction = Fraction()
    complete: bool = True

    def add(self, value: Fraction | None):
        if value is None:
            self.complete = False
        else:
            self.value += value


def rounded_groups[K](
    groups: dict[K, Amount], places: int, target: Fraction | None = None
) -> dict[K, Fraction]:
    """Allocate residual minor units so both breakdowns reconcile on display."""
    scale = 10**places
    scaled = {key: amount.value * scale for key, amount in groups.items()}
    units = {key: n.__floor__() for key, n in scaled.items()}
    total_units = (
        round(sum(scaled.values())) if target is None else round(target * scale)
    )
    residual = total_units - sum(units.values())
    if units and residual:
        ordered = sorted(
            units, key=lambda k: scaled[k] - units[k], reverse=residual > 0
        )
        step = 1 if residual > 0 else -1
        cycles, extra = divmod(abs(residual), len(ordered))
        for i, key in enumerate(ordered):
            units[key] += step * (cycles + (i < extra))
    return {key: Fraction(n, scale) for key, n in units.items()}


def excluded_paths(directory, paths):
    with (directory / "config.toml").open("rb") as file:
        selectors = tomllib.load(file).get("reporting", {}).get("exclude_accounts", [])
    if not isinstance(selectors, list) or not all(
        isinstance(s, str) for s in selectors
    ):
        raise ValueError(
            "reporting.exclude_accounts must be an array of full account paths or GUIDs."
        )
    roots = set()
    for selector in selectors:
        matches = [
            guid
            for guid, path in paths.items()
            if path and selector in (guid, ":".join(path))
        ]
        if len(matches) != 1:
            raise ValueError(
                f"Unknown or ambiguous reporting.exclude_accounts entry: {selector}"
            )
        roots.add(matches[0])
    return roots


def report_timestamp(value: datetime) -> str:
    return value.astimezone().isoformat(sep=" ", timespec="seconds")


@dataclass
class AssetPosition:
    valuation: Valuation
    asset_class: str
    purpose: str
    instrument_type: str
    name: str
    symbol: str
    currency_unit: bool
    liquidity: str
    maturity: str | None


@dataclass
class FinancialSnapshot:
    base: str
    places: int
    synced: str
    assets: Amount
    debts: Amount
    purposes: dict[str, Amount]
    classes: dict[str, Amount]
    cells: dict[str, dict[str, Amount]]
    positions: list[AssetPosition]
    quality: dict[str, list[tuple[str, str, str]]]

    def scoped_totals(self, scope):
        _, selected = SCOPES[scope]
        groups = {}
        total = Amount()
        for key, row in self.cells.items():
            group = Amount()
            for purpose in selected:
                cell = row[purpose]
                group.add(cell.value if cell.complete else None)
            groups[key] = group
            total.add(group.value if group.complete else None)

        values = rounded_groups(groups, self.places)
        if scope == "all" and total.complete:
            values = {
                key: sum(row.values()) for key, row in self.displayed_cells().items()
            }
        return groups, total, values

    def displayed_cells(self) -> dict[str, dict[str, Fraction]]:
        # Allocate each purpose's displayed total across its classes. Both reports
        # then use the same minor units in the cross-tab and its margins.
        values = {key: {} for key in self.classes}
        totals = rounded_groups(self.purposes, self.places)
        for purpose in self.purposes:
            column = {key: row[purpose] for key, row in self.cells.items()}
            for key, value in rounded_groups(
                column, self.places, totals[purpose]
            ).items():
                values[key][purpose] = value
        return values


def financial_snapshot(directory: Path, cutoff: date) -> FinancialSnapshot:
    base = reporting_currency(directory)
    purposes = {key: Amount() for key in classification.INVESTMENT_PURPOSES}
    classes = {key: Amount() for key in classification.ASSET_CLASSES}
    cells = {key: {purpose: Amount() for purpose in purposes} for key in classes}
    quality = {
        check: []
        for check in (
            "Missing Prices",
            "Stale Prices",
            "Missing FX Rates",
            "Unclassified Assets",
            "Unallocated Assets",
        )
    }
    classified = []
    debts = Amount()
    assets = Amount()
    with market.connection(directory) as db:
        db.execute("BEGIN")
        names = dict(db.execute("SELECT guid, fullname FROM gnucash_commodities"))
        positions = valuations(db, cutoff, base)
        accounts, paths = account_hierarchy(db)
        excluded = excluded_paths(directory, paths)
        for guid in sorted(paths, key=lambda g: len(paths[g])):
            if accounts[guid][0] in excluded:
                excluded.add(guid)
        places = currency_places(db).get(base, 2)
        synced = db.execute(
            "SELECT finished_at FROM fot_sync_logs WHERE status='success' ORDER BY id DESC LIMIT 1"
        ).fetchone()[0]
        for item in positions:
            holding = item.balance
            if holding.guid in excluded:
                continue
            (asset_class, instrument_type), purpose, _ = (
                classification.effective_account(
                    db, accounts, paths, holding.guid, holding.commodity_guid, cutoff
                )
            )
            origin = (holding.path, holding.unit)
            if item.native is None:
                reason = (
                    f"No price through {cutoff}"
                    if item.currency
                    else "No security mapping"
                )
                quality["Missing Prices"].append((*origin, reason))
            if item.missing_fx:
                quality["Missing FX Rates"].append(
                    (*origin, f"No {item.currency}/{base} rate through {cutoff}")
                )
            if item.price and stale_price(
                item.price["observed_on"], cutoff, item.price["symbol"], instrument_type
            ):
                quality["Stale Prices"].append(
                    (
                        *origin,
                        f"{item.price['source']} {item.price['symbol']}, last close {item.price['observed_on']}",
                    )
                )
            if holding.kind in LIABILITIES:
                debts.add(-item.converted if item.converted is not None else None)
                continue
            gaps = []
            if asset_class not in classes or asset_class == "unclassified":
                gaps.append(f"Asset Class: {asset_class or 'not set'}")
                asset_class = "unclassified"
            if (
                instrument_type not in classification.INSTRUMENT_TYPES
                or instrument_type == "unclassified"
            ):
                gaps.append(f"Instrument Type: {instrument_type or 'not set'}")
            if gaps:
                quality["Unclassified Assets"].append((*origin, ", ".join(gaps)))
            if purpose not in purposes or purpose == "unallocated":
                quality["Unallocated Assets"].append(
                    (*origin, f"Investment Purpose: {purpose or 'not set'}")
                )
                purpose = "unallocated"
            namespace, mnemonic = accounts[holding.guid][4:6]
            classified.append(
                AssetPosition(
                    item,
                    asset_class,
                    purpose,
                    instrument_type or "unclassified",
                    names.get(holding.commodity_guid) or mnemonic,
                    mnemonic,
                    namespace in {"CURRENCY", "ISO4217"},
                    classification.liquidity_type(db, holding.guid, cutoff),
                    classification.assignment(
                        db, "maturity-date", holding.guid, "", cutoff
                    ),
                )
            )
            assets.add(item.converted)
            purposes[purpose].add(item.converted)
            classes[asset_class].add(item.converted)
            cells[asset_class][purpose].add(item.converted)
    return FinancialSnapshot(
        base,
        places,
        synced,
        assets,
        debts,
        purposes,
        classes,
        cells,
        classified,
        quality,
    )


def financial_summary(directory: Path, cutoff: date) -> str:
    snapshot = financial_snapshot(directory, cutoff)
    assets, debts = snapshot.assets, snapshot.debts
    purposes, classes = snapshot.purposes, snapshot.classes
    base, places = snapshot.base, snapshot.places
    synced, quality = snapshot.synced, snapshot.quality

    grouping = "," if sys.stdout.isatty() else ""

    def money(value):
        return format(value, f"{grouping}.{places}f")

    def ratio(value, denominator):
        return format(100 * value / denominator, ".2f") + "%" if denominator else "N/A"

    def amount(row):
        return money(row.value) if row.complete else "INCOMPLETE"

    def breakdown(title, heading, groups, labels, keep_empty, values):
        rows = []
        for key, group in groups.items():
            if group.complete and not group.value and key not in keep_empty:
                continue
            rows.append(
                [
                    labels[key].label,
                    money(values[key]) if assets.complete else amount(group),
                    ratio(group.value, assets.value) if assets.complete else "N/A",
                ]
            )
        return table(
            [heading, f"Market Value ({base})", "Weight (%)"],
            rows,
            title=title,
            numeric=(1, 2),
        )

    complete = assets.complete and debts.complete
    net = Amount(assets.value - debts.value, complete)
    invested = purposes["investment"]
    pending = purposes["pending_investment"]
    investable = Amount(
        invested.value + pending.value, invested.complete and pending.complete
    )
    sections = [
        report_information(
            "Financial Asset Summary",
            [
                ["Valuation Date", cutoff.isoformat()],
                ["Base Currency", base],
                [
                    "Generated At",
                    report_timestamp(datetime.now().astimezone()),
                ],
                [
                    "Last Synced At",
                    report_timestamp(datetime.fromisoformat(synced)),
                ],
                ["Status", "Complete" if complete else "Incomplete"],
            ],
        ),
        table(
            ["Metric", f"Amount ({base})"],
            [
                ["Total Financial Assets", amount(assets)],
                ["Total Liabilities", amount(debts)],
                ["Net Financial Assets", amount(net)],
            ],
            title="Financial Position",
            numeric=(1,),
        ),
        breakdown(
            "Capital by Purpose",
            "Investment Purpose",
            purposes,
            classification.INVESTMENT_PURPOSES,
            purposes.keys(),
            rounded_groups(purposes, places),
        ),
        table(
            ["Metric", "Value"],
            [
                [f"Investable Assets ({base})", amount(investable)],
                [f"Invested Capital ({base})", amount(invested)],
                [f"Pending Investment ({base})", amount(pending)],
                [
                    "Invested Ratio",
                    ratio(invested.value, investable.value)
                    if investable.complete
                    else "N/A",
                ],
                [
                    "Pending Ratio",
                    ratio(pending.value, investable.value)
                    if investable.complete
                    else "N/A",
                ],
            ],
            title="Investment Capital",
            numeric=(1,),
        ),
        breakdown(
            "Asset Class Overview",
            "Asset Class",
            classes,
            classification.ASSET_CLASSES,
            {"unclassified"},
            {key: sum(row.values()) for key, row in snapshot.displayed_cells().items()},
        ),
        table(
            ["Check", "Count"],
            [[name, str(len(issues))] for name, issues in quality.items()],
            title="Data Quality",
            numeric=(1,),
        ),
    ]
    sources = [[check, *issue] for check, issues in quality.items() for issue in issues]
    if sources:
        sections.append(
            table(
                ["Check", "Account", "Unit", "Issue"],
                sources,
                title="Data Quality Sources",
            )
        )
    return "\n\n".join(sections)
