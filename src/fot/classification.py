import sqlite3
from dataclasses import dataclass
from datetime import date

from .portfolio import account_hierarchy


@dataclass(frozen=True)
class ClassificationOption:
    label: str
    description: str


INVESTMENT_PURPOSES = {
    "reserve": ClassificationOption(
        "Spending Reserve", "Funds set aside for non-investment spending."
    ),
    "pending_investment": ClassificationOption(
        "Pending Investment",
        "Funds awaiting completion of their investment allocation.",
    ),
    "investment": ClassificationOption(
        "Investment", "Funds allocated to a defined investment strategy."
    ),
    "unallocated": ClassificationOption(
        "Unallocated", "Funds whose intended use has not yet been decided."
    ),
}


INSTRUMENT_TYPES = {
    "cash": ClassificationOption(
        "Cash", "Cash held directly, including bank balances."
    ),
    "gic": ClassificationOption(
        "GIC", "A guaranteed investment certificate held as a term deposit."
    ),
    "stock": ClassificationOption(
        "Stock", "Shares held directly in an individual company."
    ),
    "bond": ClassificationOption("Bond", "A debt security held directly."),
    "etf": ClassificationOption(
        "ETF", "An exchange-traded fund, such as XEQT or XBAL."
    ),
    "fund": ClassificationOption(
        "Fund", "A fund held outside an ETF structure, such as a mutual fund."
    ),
    "portfolio": ClassificationOption(
        "Portfolio",
        "A collection of investments tracked as a single holding.",
    ),
    "crypto": ClassificationOption(
        "Crypto", "Cryptoassets held directly, such as BTC or ETH."
    ),
    "property": ClassificationOption("Property", "Real estate held directly."),
    "other": ClassificationOption(
        "Other", "A known instrument type outside the listed categories."
    ),
    "unclassified": ClassificationOption(
        "Unclassified", "Explicitly leave the instrument type undetermined."
    ),
}

ASSET_CLASSES = {
    "cash": ClassificationOption("Cash", "Cash balances and cash equivalents."),
    "fixed_income": ClassificationOption(
        "Fixed Income", "Exposure to bonds, GICs and other fixed-income investments."
    ),
    "equity": ClassificationOption(
        "Equity", "Exposure to stocks, directly or through funds such as XEQT."
    ),
    "real_estate": ClassificationOption(
        "Real Estate", "Exposure to real estate, directly or through a fund."
    ),
    "commodities": ClassificationOption(
        "Commodities", "Exposure to physical commodities such as gold or oil."
    ),
    "crypto": ClassificationOption(
        "Crypto", "Exposure to cryptoassets such as Bitcoin or Ethereum."
    ),
    "multi_asset": ClassificationOption(
        "Multi-Asset", "A mix of asset classes, such as XBAL's stocks and bonds."
    ),
    "other": ClassificationOption(
        "Other", "A known asset class outside the listed categories."
    ),
    "unclassified": ClassificationOption(
        "Unclassified", "Explicitly leave the asset class undetermined."
    ),
}

LIQUIDITY_TYPES = {
    "immediate": ClassificationOption(
        "Immediate",
        "Available to spend without a sale or redemption, such as unrestricted cash.",
    ),
    "marketable": ClassificationOption(
        "Marketable",
        "Can be sold on a market, such as a tradable stock, ETF, or cryptoasset.",
    ),
    "redeemable": ClassificationOption(
        "Redeemable", "Can be redeemed under the product terms, such as a cashable GIC."
    ),
    "locked": ClassificationOption(
        "Locked",
        "Unavailable until a date or condition is met, such as a non-redeemable GIC.",
    ),
    "illiquid": ClassificationOption(
        "Illiquid", "Lacks an effective trading market or regular redemption mechanism."
    ),
    "unknown": ClassificationOption(
        "Unknown", "Liquidity conditions have not been confirmed."
    ),
}

FIXED_OPTIONS = {
    "liquidity-type": LIQUIDITY_TYPES,
    "asset-class": ASSET_CLASSES,
    "purpose": INVESTMENT_PURPOSES,
    "instrument-type": INSTRUMENT_TYPES,
}


# Empty GUID components denote a commodity-wide or account-wide assignment.
def assignment(
    db: sqlite3.Connection, dimension: str, account: str, commodity: str, day: date
) -> str | None:
    row = db.execute(
        """SELECT value FROM classifications
           WHERE dimension=? AND account_guid=? AND commodity_guid=? AND effective_on<=?
           ORDER BY effective_on DESC LIMIT 1""",
        (dimension, account, commodity, day.isoformat()),
    ).fetchone()
    return row[0] if row else None


def liquidity_type(db: sqlite3.Connection, account: str, day: date) -> str:
    return assignment(db, "liquidity-type", account, "", day) or "unknown"


def assign(
    db: sqlite3.Connection,
    dimension: str,
    account: str,
    commodity: str,
    day: date,
    value: str | None,
) -> None:
    if dimension == "maturity-date" and value is not None:
        try:
            canonical = date.fromisoformat(value).isoformat()
        except ValueError:
            canonical = None
        if value != canonical:
            raise ValueError("Enter a valid maturity date in YYYY-MM-DD format.")
    options = FIXED_OPTIONS.get(dimension)
    if options and value is not None and value not in options:
        raise ValueError(f"{dimension} must be one of: " + ", ".join(options))
    db.execute(
        """INSERT INTO classifications
           (dimension, account_guid, commodity_guid, effective_on, value)
           VALUES (?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET value=excluded.value""",
        (dimension, account, commodity, day.isoformat(), value),
    )


def commodity_id(db: sqlite3.Connection, selector: str) -> str:
    rows = db.execute(
        """SELECT guid FROM gnucash_commodities WHERE upper(namespace) != 'TEMPLATE'
           AND (guid=? OR namespace || ':' || mnemonic=?)""",
        (selector, selector),
    ).fetchall()
    if len(rows) != 1:
        raise ValueError(
            f"Unknown or ambiguous commodity: {selector}. Use NAMESPACE:SYMBOL or its GUID."
        )
    return rows[0][0]


def instrument_classes(
    db: sqlite3.Connection, selector: str, day: date, changes: dict[str, str | None]
) -> list[list[str]]:
    guid = commodity_id(db, selector)
    for dimension, value in changes.items():
        assign(db, dimension, "", guid, day, value)
    return [
        [
            selector,
            *(
                assignment(db, dim, "", guid, day) or "Unclassified"
                for dim in ("asset-class", "instrument-type")
            ),
        ]
    ]


def account_classes(
    db: sqlite3.Connection,
    selector: str,
    instrument: str | None,
    day: date,
    changes: dict[str, str | None],
) -> list[list[str]]:
    accounts, paths = account_hierarchy(db)
    matches = [
        guid
        for guid, path in paths.items()
        if path and selector in (guid, ":".join(path))
    ]
    if len(matches) != 1:
        raise ValueError(
            f"Unknown or ambiguous account: {selector}. Use its full path or GUID."
        )
    guid = matches[0]
    _, _, _, account_commodity, namespace, mnemonic, _ = accounts[guid]
    commodity = commodity_id(db, instrument) if instrument else ""
    if instrument and commodity != account_commodity:
        raise ValueError("The instrument must match the account's GnuCash commodity.")
    for dimension, value in changes.items():
        scope = commodity if dimension == "purpose" else ""
        assign(db, dimension, guid, scope, day, value)
    classes, purpose, source = effective_account(
        db, accounts, paths, guid, commodity, day
    )
    return [
        [
            ":".join(paths[guid]),
            f"{namespace}:{mnemonic}" if mnemonic else "No commodity",
            purpose or "Unclassified",
            (":".join(source) if source else "Holding") if purpose else "Not assigned",
            *(value or "Unclassified" for value in classes),
            liquidity_type(db, guid, day),
        ]
    ]


def effective_account(db, accounts, paths, guid, commodity, day):
    account_commodity = accounts[guid][3]
    classes = [
        assignment(db, dim, guid, "", day)
        or assignment(db, dim, "", account_commodity, day)
        for dim in ("asset-class", "instrument-type")
    ]
    purpose = assignment(db, "purpose", guid, commodity, day) if commodity else None
    source = None
    node = guid
    while not purpose and node is not None:
        purpose = assignment(db, "purpose", node, "", day)
        source = paths[node]
        node = accounts[node][0]
    return classes, purpose, source
