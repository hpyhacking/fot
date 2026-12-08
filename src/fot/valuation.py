import sqlite3
import tomllib
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from pathlib import Path

from . import market
from .portfolio import Balance, account_balances


def reporting_currency(directory: Path) -> str:
    with (directory / "config.toml").open("rb") as file:
        reporting = tomllib.load(file).get("reporting")
    base = reporting.get("base_currency") if isinstance(reporting, dict) else None
    if not isinstance(base, str) or not (
        len(base) == 3 and base.isascii() and base.isalpha() and base.isupper()
    ):
        raise ValueError(
            "Set reporting.base_currency to a three-letter uppercase currency code."
        )
    return base


def currency_places(db: sqlite3.Connection) -> dict[str, int]:
    rows = db.execute(
        "SELECT mnemonic, fraction FROM gnucash_commodities WHERE namespace IN ('CURRENCY','ISO4217')"
    )
    return {
        code: len(str(fraction)) - 1
        for code, fraction in rows
        if str(fraction).rstrip("0") == "1"
    }


@dataclass(frozen=True)
class Valuation:
    balance: Balance
    currency: str | None
    price: sqlite3.Row | None
    fx: sqlite3.Row | None
    native: Fraction | None
    converted: Fraction | None
    missing_fx: bool


def valuations(
    db: sqlite3.Connection, cutoff: date, base: str, account: str | None = None
) -> list[Valuation]:
    settings = market.settings(db)
    securities = {
        row["commodity_guid"]: row for row in settings if row["commodity_guid"]
    }
    pairs = {row["selector"]: row for row in settings if row["kind"] == "fx"}
    currencies = {
        row[0]
        for row in db.execute(
            "SELECT guid FROM gnucash_commodities WHERE namespace IN ('CURRENCY','ISO4217')"
        )
    }
    observations = {}

    def observation(mapping):
        if mapping is None:
            return None
        key = mapping["instrument_id"]
        if key not in observations:
            observations[key] = market.lookup(db, mapping, cutoff)
        return observations[key]

    result = []
    for balance in account_balances(db, cutoff, account):
        if not balance.quantity:
            continue
        price = None
        currency = balance.unit
        native = balance.quantity
        if balance.commodity_guid not in currencies:
            mapping = securities.get(balance.commodity_guid)
            price = observation(mapping)
            currency = mapping["currency"] if mapping else None
            native = None
            if price:
                currency = price["currency"]
                native = balance.quantity * Fraction(price["value"])
        needs_fx = currency is not None and currency != base
        fx = observation(pairs.get(f"{currency}/{base}")) if needs_fx else None
        converted = native
        if needs_fx:
            converted = (
                native * Fraction(fx["value"]) if native is not None and fx else None
            )
        result.append(
            Valuation(
                balance, currency, price, fx, native, converted, needs_fx and fx is None
            )
        )
    return result
