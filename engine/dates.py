import calendar
from datetime import date, timedelta


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def add_years(d: date, years: int) -> date:
    return add_months(d, 12 * years)


def full_years(start: date, end: date) -> int:
    """Completed years from start to end (age on 'end' for someone born on 'start')."""
    return end.year - start.year - ((end.month, end.day) < (start.month, start.day))


def age_at(d: date, age_today: int, today: date) -> tuple[int, int]:
    """Possible ages at date d, knowing only the age today (no birth date).

    The birth date lies between (today - (age+1) years + 1 day) and (today - age years),
    so the age at d is one of at most two values. Returns (lowest, highest).
    """
    latest_birth = add_years(today, -age_today)
    earliest_birth = add_years(today, -(age_today + 1)) + timedelta(days=1)
    return full_years(latest_birth, d), full_years(earliest_birth, d)
