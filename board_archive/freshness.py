"""Whether the boards are still being read as often as they should be.

The runs of the archives are started from outside GitHub, whose own schedule only starts a few of them a day.
If that trigger stops, nothing fails: the archives just get a few readings a day. This check notices, by
counting the readings of the last hours in every archive.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from .aircraft import fetch_raw
from .airports import Airport
from .store import GREGORIAN, READINGS, date_key, tehran_day

READING_INTERVAL = 10  # minutes
WINDOW = timedelta(hours=3)

# Fewer than this share of the expected readings is worth an alert. Single failed readings are not, nor is
# an hour of trouble at an airport's site.
ENOUGH = 0.5


def recent_readings(airport: Airport, now: datetime, fetch: Callable[[str, str], str | None] = fetch_raw) -> int:
    """How many readings an archive got in the window before ``now``."""
    start = now - WINDOW
    made = 0
    for day in sorted({tehran_day(start), tehran_day(now)}):
        text = fetch(airport.repo, f"{READINGS}/{GREGORIAN}/{date_key(day, GREGORIAN)}") or ""
        made += sum(start < datetime.fromisoformat(json.loads(line)["at"]) <= now for line in text.splitlines())
    return made


def check(
    airports: list[Airport], now: datetime, fetch: Callable[[str, str], str | None] = fetch_raw
) -> list[str]:
    """The airports whose board was hardly read, after printing the count of each."""
    expected = int(WINDOW.total_seconds() // 60) // READING_INTERVAL
    with ThreadPoolExecutor(8) as pool:
        counts = list(pool.map(lambda airport: recent_readings(airport, now, fetch), airports))
    for airport, made in zip(airports, counts):
        print(f"{airport.iata}: {made} of {expected} readings in the last {WINDOW.total_seconds() / 3600:g} hours")
    return [airport.iata for airport, made in zip(airports, counts) if made < expected * ENOUGH]
