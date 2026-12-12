"""Expected US equity trading dates for the prepared dataset (2015 onward).

Early closes count as sessions. This calendar tests for missing dates and
does not certify bar coverage within a session.
"""

from datetime import date, timedelta
from functools import lru_cache

from pandas.tseries.holiday import (
    AbstractHolidayCalendar,
    GoodFriday,
    Holiday,
    USLaborDay,
    USMartinLutherKingJr,
    USMemorialDay,
    USPresidentsDay,
    USThanksgivingDay,
    nearest_workday,
    sunday_to_monday,
)


class _USMarketClosures(AbstractHolidayCalendar):
    rules = [
        Holiday("New Year", month=1, day=1, observance=sunday_to_monday),
        USMartinLutherKingJr,
        USPresidentsDay,
        GoodFriday,
        USMemorialDay,
        Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
        Holiday("Independence Day", month=7, day=4, observance=nearest_workday),
        USLaborDay,
        USThanksgivingDay,
        Holiday("Christmas", month=12, day=25, observance=nearest_workday),
    ]


@lru_cache(maxsize=128)
def us_equity_sessions(start: date, end: date) -> tuple[date, ...]:
    """Return expected sessions, inclusive of both configured dates."""
    closures = set(_USMarketClosures().holidays(start, end).date)
    closures.update({date(2018, 12, 5), date(2025, 1, 9)})
    dates = (start + timedelta(days=i) for i in range((end - start).days + 1))
    return tuple(day for day in dates if day.weekday() < 5 and day not in closures)


def regular_close_minute(day: date) -> int:
    """Scheduled half-days for US equity sessions during the source period."""
    if (day.month, day.day) in {(7, 3), (12, 24)} or (day.month == 11 and day.weekday() == 4 and 23 <= day.day <= 29):
        return 13 * 60
    return 16 * 60
