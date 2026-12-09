import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

from .migrations import APPLICATION_ID
from .portfolio import ASSETS, account_balances, format_quantity
from .providers import PROVIDERS
from .workspace import DATABASE_NAME

# Read activity from the last committed snapshot, even after a failed sync.
CATALOG = """
SELECT i.*, COALESCE(c.namespace || ':' || c.mnemonic, i.selector) AS label,
       (i.commodity_guid IS NULL OR c.guid IS NOT NULL) AS active
FROM instrument_settings i LEFT JOIN gnucash_commodities c ON c.guid=i.commodity_guid
"""
SECURITIES = """
SELECT guid, namespace || ':' || mnemonic AS label, fullname FROM gnucash_commodities
WHERE upper(namespace) NOT IN ('CURRENCY','ISO4217','TEMPLATE')
"""


@contextmanager
def connection(directory: Path, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    path = (directory / DATABASE_NAME).resolve()
    with closing(
        sqlite3.connect(f"{path.as_uri()}?mode={'rw' if write else 'ro'}", uri=True)
    ) as db:
        db.row_factory = sqlite3.Row
        if db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
            raise ValueError("Expected a FOT database.")
        if not db.execute(
            "SELECT 1 FROM sqlite_schema WHERE name='instrument_settings'"
        ).fetchone():
            raise ValueError("Run fot migrate before using market data.")
        db.execute("PRAGMA foreign_keys=ON")
        yield db


def settings(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute(CATALOG + " ORDER BY label, instrument_id").fetchall()


def pending(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute(
        SECURITIES
        + " AND NOT EXISTS (SELECT 1 FROM instrument_settings WHERE commodity_guid=guid) ORDER BY label"
    ).fetchall()


def _currency(code: str) -> str:
    if not re.fullmatch("[A-Z]{3}", code):
        raise ValueError("Expected a three-letter uppercase currency code.")
    return code


def configure(
    db: sqlite3.Connection,
    selector: str,
    source: str,
    symbol: str,
    currency: str,
    enabled: bool,
    *,
    fx: bool = False,
    watch: bool = False,
) -> int:
    if (not fx and source != "manual" and not symbol.strip()) or not selector.strip():
        raise ValueError("A symbol and selector are required.")
    if source not in PROVIDERS or (
        not fx and not PROVIDERS[source].supports_securities
    ):
        raise ValueError("Unsupported provider for this instrument.")
    guid = None
    if fx:
        if not re.fullmatch("[A-Z]{3}/[A-Z]{3}", selector):
            raise ValueError("Use BASE/QUOTE, for example USD/CAD.")
        base, currency = selector.split("/")
        if base == currency:
            raise ValueError("FX currencies must differ.")
        symbol = PROVIDERS[source].fx_symbol(base, currency)
    else:
        matches = db.execute(
            f"SELECT * FROM ({SECURITIES}) WHERE guid=? OR label=?",
            (selector, selector),
        ).fetchall()
        if len(matches) == 1:
            guid, selector, _ = matches[0]
        elif matches or not watch:
            raise ValueError(
                "Unknown or ambiguous security. Use a GUID from instrument pending, or --watch for an unowned security."
            )
        elif ":" not in selector or "/" in selector:
            raise ValueError("Use NAMESPACE:SYMBOL for a watch instrument.")
    if source == "manual":
        symbol = symbol.strip() or selector.split(":", 1)[-1]
        enabled = False
    currency = _currency(currency)
    if guid:
        existing = db.execute(
            "SELECT * FROM instrument_settings WHERE commodity_guid=?", (guid,)
        ).fetchone()
        # A manually tracked listing can become a holding on explicit configuration.
        if not existing:
            existing = db.execute(
                "SELECT * FROM instrument_settings WHERE selector=? AND commodity_guid IS NULL AND kind='security'",
                (selector,),
            ).fetchone()
    else:
        existing = db.execute(
            "SELECT * FROM instrument_settings WHERE selector=? AND commodity_guid IS NULL",
            (selector,),
        ).fetchone()
    values = (
        guid,
        selector,
        "fx" if fx else "security",
        source,
        symbol,
        currency,
        int(enabled),
    )
    if existing:
        db.execute(
            "UPDATE instrument_settings SET (commodity_guid,selector,kind,source,symbol,currency,auto_update)=(?,?,?,?,?,?,?) WHERE instrument_id=?",
            (*values, existing["instrument_id"]),
        )
        return existing["instrument_id"]
    return db.execute(
        "INSERT INTO instrument_settings(commodity_guid,selector,kind,source,symbol,currency,auto_update) VALUES (?,?,?,?,?,?,?)",
        values,
    ).lastrowid


def resolve(db: sqlite3.Connection, selector: str) -> sqlite3.Row:
    rows = [
        r
        for r in settings(db)
        if selector in (r["label"], r["commodity_guid"], str(r["instrument_id"]))
    ]
    if len(rows) != 1:
        raise ValueError(
            "Unknown or ambiguous mapping. See fot instrument list and use the local ID."
        )
    return rows[0]


def storage(row: sqlite3.Row) -> tuple[str, str]:
    return ("fx_rates", "rate") if row["kind"] == "fx" else ("market_prices", "close")


def lookup(db: sqlite3.Connection, row: sqlite3.Row, day: date) -> sqlite3.Row | None:
    table, field = storage(row)
    return db.execute(
        f"SELECT observed_on,{field} AS value,currency,source,symbol FROM {table} WHERE instrument_id=? AND observed_on<=? ORDER BY observed_on DESC LIMIT 1",
        (row["instrument_id"], day.isoformat()),
    ).fetchone()


def format_price(value: str, *, grouped: bool = False, money: bool = False) -> str:
    grouping = "," if grouped else ""
    if not money and "/" not in value:
        return format(Decimal(value), f"{grouping}f")
    price = Fraction(value)
    if abs(price) < 1:
        return format(price, ".6g")
    return format(price, f"{grouping}.2f")


def record_price(
    db: sqlite3.Connection,
    selector: str | None,
    day: date,
    amount: str,
    *,
    account: str | None = None,
) -> tuple[str, str, str]:
    if day > date.today():
        raise ValueError("The price date cannot be in the future.")
    try:
        number = Decimal(amount)
    except InvalidOperation:
        raise ValueError("Enter a positive decimal amount.") from None
    if not number.is_finite() or number <= 0:
        raise ValueError("Enter a positive decimal amount.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        holding = None
        if account is not None:
            balances = account_balances(db, day, account)
            holding = next((b for b in balances if b.path == account), None)
            if holding is None or holding.kind not in ASSETS:
                raise ValueError("Select an asset account with an assigned commodity.")
        if selector is not None:
            row = resolve(db, selector)
        elif holding is not None:
            row = db.execute(
                CATALOG + " WHERE i.commodity_guid=?", (holding.commodity_guid,)
            ).fetchone()
            if row is None:
                raise ValueError(
                    f"{holding.unit} has no provider mapping. Configure --source manual first."
                )
        else:
            raise ValueError("Specify a security when recording a unit price.")
        if holding is not None and holding.commodity_guid != row["commodity_guid"]:
            raise ValueError("The selected account must hold this security.")
        if row["source"] != "manual" or row["kind"] != "security":
            raise ValueError(
                f"{row['label']} uses provider '{row['source']}'. Manual entry requires --source manual."
            )
        price = str(number)
        if holding is not None:
            if holding.quantity <= 0:
                raise ValueError(
                    "The account must have a positive quantity on the price date."
                )
            price = format_quantity(Fraction(number) / holding.quantity)
        db.execute(
            """INSERT INTO market_prices
               (instrument_id, observed_on, close, currency, source, symbol, fetched_at)
               VALUES (?, ?, ?, ?, 'manual', ?, ?)
               ON CONFLICT(instrument_id, observed_on) DO UPDATE SET
                 close=excluded.close, currency=excluded.currency, source=excluded.source,
                 symbol=excluded.symbol, fetched_at=excluded.fetched_at, adjusted_close=NULL""",
            (
                row["instrument_id"],
                day.isoformat(),
                price,
                row["currency"],
                row["symbol"],
                datetime.now(UTC).isoformat(),
            ),
        )
    return row["label"], price, row["currency"]


class RefreshCounts(NamedTuple):
    fetched: int
    inserted: int
    updated: int
    unchanged: int


def refresh(
    db: sqlite3.Connection,
    row: sqlite3.Row,
    end: date,
    start: date | None = None,
    *,
    directory: Path,
) -> RefreshCounts:
    if end > date.today() or (start and start > end):
        raise ValueError("Invalid market date range.")
    table, field = storage(row)
    previous = db.execute(
        f"SELECT MAX(observed_on) FROM {table} WHERE instrument_id=? AND source=? AND symbol=? AND currency=? AND observed_on<=?",
        (
            row["instrument_id"],
            row["source"],
            row["symbol"],
            row["currency"],
            end.isoformat(),
        ),
    ).fetchone()[0]
    begin = start or (date.fromisoformat(previous) if previous else None)
    observations = PROVIDERS[row["source"]].observations(
        row["symbol"], begin, end, directory
    )
    points = {
        p.day: p
        for p in observations
        if p.day <= end and (begin is None or p.day >= begin)
    }
    if not points and (not previous or start is not None):
        raise ValueError("No published observations in the requested range.")
    if not points:
        return RefreshCounts(len(observations), 0, 0, 0)
    if begin is None:
        latest = max(points)
        points = {latest: points[latest]}
    fetched = datetime.now(UTC).isoformat()
    with db:
        db.execute("BEGIN IMMEDIATE")
        current = db.execute(
            CATALOG + " WHERE i.instrument_id=?", (row["instrument_id"],)
        ).fetchone()
        if current != row:
            raise ValueError("Instrument mapping changed during update. Retry.")
        columns = [field, "currency", "source", "symbol", "fetched_at"]
        if table == "market_prices":
            columns.append("adjusted_close")
        records = []
        existing = {
            record["observed_on"]: record
            for record in db.execute(
                f"SELECT * FROM {table} WHERE instrument_id=? AND observed_on BETWEEN ? AND ?",
                (
                    row["instrument_id"],
                    min(points).isoformat(),
                    max(points).isoformat(),
                ),
            )
        }
        inserted = updated = unchanged = 0
        for point in points.values():
            old = existing.get(point.day.isoformat())
            if old is None:
                inserted += 1
            else:
                adjusted = old["adjusted_close"] if table == "market_prices" else None
                if (
                    Fraction(old[field]) == point.close
                    and (
                        table != "market_prices"
                        or (Decimal(adjusted) if adjusted is not None else None)
                        == point.adjusted_close
                    )
                    and all(
                        old[key] == row[key] for key in ("currency", "source", "symbol")
                    )
                ):
                    unchanged += 1
                    continue
                updated += 1
            record = [
                row["instrument_id"],
                point.day.isoformat(),
                str(point.close),
                row["currency"],
                row["source"],
                row["symbol"],
                fetched,
            ]
            if table == "market_prices":
                record.append(
                    str(point.adjusted_close)
                    if point.adjusted_close is not None
                    else None
                )
            records.append(record)
        params = ",".join("?" for _ in range(len(columns) + 2))
        updates = ",".join(f"{col}=excluded.{col}" for col in columns)
        db.executemany(
            f"INSERT INTO {table}(instrument_id,observed_on,{','.join(columns)}) VALUES ({params}) "
            f"ON CONFLICT(instrument_id,observed_on) DO UPDATE SET {updates}",
            records,
        )
    return RefreshCounts(len(observations), inserted, updated, unchanged)
