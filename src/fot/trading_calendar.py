from datetime import date, timedelta
from functools import cache

from dateutil.easter import easter

DAY = timedelta(days=1)


def weekday_on_or_after(year, month, day, weekday=0):
    start = date(year, month, day)
    return start + ((weekday - start.weekday()) % 7) * DAY


@cache
def tsx_holidays(year: int) -> set[date]:
    holidays = {
        easter(year) - 2 * DAY,
        weekday_on_or_after(year, 5, 18),
        weekday_on_or_after(year, 8, 1),
        weekday_on_or_after(year, 9, 1),
        weekday_on_or_after(year, 10, 8),
    }
    if year >= 2008:
        holidays.add(weekday_on_or_after(year, 2, 15))
    for month, day in ((1, 1), (7, 1), (12, 25), (12, 26)):
        observed = date(year, month, day)
        while observed.weekday() >= 5 or observed in holidays:
            observed += DAY
        holidays.add(observed)
    return holidays


@cache
def us_holidays(year: int) -> set[date]:
    new_year = date(year, 1, 1)
    holidays = {
        new_year + DAY if new_year.weekday() == 6 else new_year,
        weekday_on_or_after(year, 2, 15),
        easter(year) - 2 * DAY,
        weekday_on_or_after(year, 5, 25),
        weekday_on_or_after(year, 9, 1),
        weekday_on_or_after(year, 11, 22, weekday=3),
    }
    if year >= 1998:
        holidays.add(weekday_on_or_after(year, 1, 15))
    fixed = [date(year, 7, 4), date(year, 12, 25)]
    if year >= 2022:
        fixed.append(date(year, 6, 19))
    for day in fixed:
        holidays.add(day + {5: -1, 6: 1}.get(day.weekday(), 0) * DAY)
    return holidays


def stale_price(
    observed: str, cutoff: date, symbol: str, instrument_type: str | None
) -> bool:
    exchange = symbol.rpartition(".")[2].upper()
    expected = cutoff
    if exchange != "CC" and instrument_type != "crypto":
        while (
            expected.weekday() >= 5
            or (exchange in {"TO", "V"} and expected in tsx_holidays(expected.year))
            or (exchange == "US" and expected in us_holidays(expected.year))
        ):
            expected -= DAY
    return date.fromisoformat(observed) < expected
