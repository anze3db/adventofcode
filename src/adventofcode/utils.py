import datetime as dt
import re

PART_1_RETURN_STR = "return part1 result"
PART_2_RETURN_STR = "return part2 result"

# Puzzles unlock at midnight US Eastern Standard Time (UTC-5). December never observes daylight saving time.
AOC_TZ = dt.timezone(dt.timedelta(hours=-5))

# Starting with 2025, Advent of Code has 12 puzzles instead of 25.
FIRST_TWELVE_DAY_YEAR = 2025


def format_time(seconds: float) -> str:
    if seconds <= 0.0:
        return "-"
    if seconds < 1e-5:
        return f"{seconds * 1e9:.2f}ns"
    if seconds < 1:
        return f"{seconds * 1000:.2f}ms"
    return f"{seconds:.2f}s"


def num_days(year: int) -> int:
    """Number of puzzles in the given year's event."""
    return 12 if year >= FIRST_TWELVE_DAY_YEAR else 25


def is_last_day(year: int, day: int) -> bool:
    """The last day of the event only has one part to solve."""
    return day == num_days(year)


def parse_day(name: str) -> int | None:
    """Extract the day number from a file name like '01', '01-alt', 'numpy03' or 'day7'."""
    match = re.search(r"\d+", name)
    return int(match.group(0)) if match else None


def unlock_time(year: int, day: int) -> dt.datetime:
    """When the puzzle for the given day unlocks."""
    return dt.datetime(year, 12, day, tzinfo=AOC_TZ)


def now() -> dt.datetime:
    return dt.datetime.now(tz=AOC_TZ)


def default_year() -> int:
    """The year AoC defaults to when AOC_YEAR isn't set: the current year in the puzzle's timezone."""
    return now().year
