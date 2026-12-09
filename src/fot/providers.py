import json
import os
import tomllib
from datetime import date
from decimal import Decimal, InvalidOperation
from http.client import HTTPException
from pathlib import Path
from typing import NamedTuple, Protocol
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import urlopen


class Observation(NamedTuple):
    day: date
    close: Decimal
    adjusted_close: Decimal | None = None


class DailyProvider(Protocol):
    supports_securities: bool

    def fx_symbol(self, base: str, quote_currency: str) -> str: ...

    def observations(
        self, symbol: str, start: date | None, end: date, directory: Path
    ) -> list[Observation]: ...


def _json(url: str, params: dict):
    # HTTPError and URLError may include a URL containing the API token.
    try:
        with urlopen(url + "?" + urlencode(params), timeout=30) as response:
            return json.load(response, parse_float=Decimal)
    except HTTPError as exc:
        raise ValueError(f"Provider returned HTTP {exc.code}.") from None
    except (OSError, HTTPException, ValueError) as exc:
        raise ValueError(f"Provider request failed ({type(exc).__name__}).") from None


def _point(day, value, adjusted=None) -> Observation:
    try:
        parsed = date.fromisoformat(day)
        number = Decimal(str(value))
        if not number.is_finite() or number <= 0:
            raise ValueError
        adjusted_close = Decimal(str(adjusted)) if adjusted is not None else None
        if adjusted_close is not None and not adjusted_close.is_finite():
            raise ValueError
        return Observation(parsed, number, adjusted_close)
    except (ValueError, TypeError, InvalidOperation):
        raise ValueError("Invalid date or price in provider response.") from None


def eodhd_token(directory: Path) -> str:
    override = os.environ.get("EODHD_API_TOKEN", "").strip()
    if override:
        return override
    try:
        with (directory / "config.toml").open("rb") as file:
            providers = tomllib.load(file).get("providers", {})
    except FileNotFoundError:
        providers = {}
    except tomllib.TOMLDecodeError:
        raise ValueError("Invalid TOML in config.toml.") from None
    settings = providers.get("eodhd", {}) if isinstance(providers, dict) else None
    token = settings.get("api_token") if isinstance(settings, dict) else None
    if isinstance(token, str) and token.strip():
        return token.strip()
    raise ValueError("Set providers.eodhd.api_token in config.toml or EODHD_API_TOKEN.")


class Eodhd:
    supports_securities = True

    def fx_symbol(self, base: str, quote_currency: str) -> str:
        return f"{base}{quote_currency}.FOREX"

    def observations(
        self, symbol: str, start: date | None, end: date, directory: Path
    ) -> list[Observation]:
        params = {
            "api_token": eodhd_token(directory),
            "fmt": "json",
            "period": "d",
            "to": end.isoformat(),
        }
        if start:
            params["from"] = start.isoformat()
        payload = _json("https://eodhd.com/api/eod/" + quote(symbol, safe=""), params)
        if not isinstance(payload, list):
            raise ValueError("Expected daily observations from EODHD.")  # noqa: TRY004 -- invalid provider payload
        try:
            return [
                _point(row["date"], row["close"], row.get("adjusted_close"))
                for row in payload
            ]
        except (TypeError, KeyError):
            raise ValueError("Incomplete EODHD observation.") from None


class Valet:
    supports_securities = False

    def fx_symbol(self, base: str, quote_currency: str) -> str:
        return f"FX{base}{quote_currency}"

    def observations(
        self, symbol: str, start: date | None, end: date, directory: Path
    ) -> list[Observation]:
        params = (
            {"end_date": end.isoformat()}
            if start or end != date.today()
            else {"recent": "1"}
        )
        if start:
            params["start_date"] = start.isoformat()
        payload = _json(
            "https://www.bankofcanada.ca/valet/observations/"
            + quote(symbol, safe="")
            + "/json",
            params,
        )
        try:
            rows = payload["observations"]
            if not isinstance(rows, list):
                raise TypeError
            return [_point(row["d"], row[symbol]["v"]) for row in rows]
        except (TypeError, KeyError):
            raise ValueError("Incomplete Bank of Canada observation.") from None


class Manual:
    supports_securities = True

    def fx_symbol(self, base: str, quote_currency: str) -> str:
        raise ValueError("Manual FX rates are not supported.")

    def observations(
        self, symbol: str, start: date | None, end: date, directory: Path
    ) -> list[Observation]:
        raise ValueError("Use fot market record to enter a manual price.")


PROVIDERS: dict[str, DailyProvider] = {
    "eodhd": Eodhd(),
    "valet": Valet(),
    "manual": Manual(),
}
