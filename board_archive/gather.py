"""What adsb.lol and Flightradar24 heard of the flights on all the boards, gathered once a day for all archives.

adsb.lol's history is about 2.5 GB a day, and a domestic flight is on two boards, so this runs in the archiver
repository and not in each archive. It writes ``legs/{year}/{month}/{day}`` (Gregorian, the UTC day a leg
started), one leg per line, and ``legs/sources``, the adsb.lol days that were read. The archives read those files
from there (see ``aircraft``).

Flightradar24 is only asked about flights that no board names an aircraft for and adsb.lol did not hear.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import adsb_lol, flightradar24
from .aircraft import LEGS, Key, Leg, dump_legs, fetch_day, match, normal_callsign, parse_legs, without_aircraft
from .airports import Airport, airports
from .flight import Record
from .store import GREGORIAN, Day, date_key, write_text

DAYS = 3  # how many finished days are looked at
QUERIES = 250  # numbers Flightradar24 is asked about in one run, about 15 minutes

Boards = dict[tuple[str, date], Day]


def fetch_boards(days: list[date]) -> Boards:
    """The day files of every airport."""
    wanted = [(airport, day) for airport in airports().values() for day in days]
    with ThreadPoolExecutor(8) as pool:
        contents = pool.map(lambda item: fetch_day(*item), wanted)
        return {(airport.iata, day): content for (airport, day), content in zip(wanted, contents)}


def flights_of(boards: Boards, airport: Airport, days: list[date]) -> dict[Key, Record]:
    return {
        (day, direction, flight_id): record
        for day in days
        for direction, entries in boards.get((airport.iata, day), {}).items()
        for flight_id, record in entries.items()
    }


def load_sources(root: Path) -> set[str]:
    path = root / LEGS / "sources"
    return {json.loads(line)["day"] for line in path.read_text().splitlines()} if path.is_file() else set()


def load_legs(root: Path, days: list[date]) -> list[Leg]:
    paths = [root / LEGS / date_key(day, GREGORIAN) for day in days]
    return [leg for path in paths if path.is_file() for leg in parse_legs(path.read_text(encoding="utf-8"))]


def store_legs(root: Path, legs: list[Leg]) -> int:
    """Add legs to the files of the days they started on. Returns how many are new."""
    by_day: dict[date, list[Leg]] = {}
    for leg in legs:
        by_day.setdefault(datetime.fromtimestamp(leg.start, timezone.utc).date(), []).append(leg)
    new = 0
    for day, items in by_day.items():
        known = load_legs(root, [day])
        merged = set(known) | set(items)
        new += len(merged) - len(set(known))
        write_text(root / LEGS / date_key(day, GREGORIAN), dump_legs(merged))
    return new


def missing_numbers(boards: Boards, days: list[date], legs: list[Leg]) -> list[str]:
    """The numbers of flights without any aircraft, those of the oldest flights first."""
    oldest: dict[str, date] = {}

    def day_of(airport: Airport, day: date) -> Day:
        return boards.get((airport.iata, day)) or {"arrivals": {}, "departures": {}}

    for airport in airports().values():
        flights = without_aircraft(airport, flights_of(boards, airport, days), day_of)
        heard = match(airport, flights, legs)
        for key, record in flights.items():
            if key not in heard:
                number = normal_callsign(record["flight_number"])
                oldest[number] = min(key[0], oldest.get(number, key[0]))
    return sorted(oldest, key=lambda number: (oldest[number], number))


def gather(
    root: Path,
    today: date,
    *,
    boards_of: Callable[[list[date]], Boards] = fetch_boards,
    read_day: Callable[[date, set[str], date], tuple[list[Leg], int] | None] = adsb_lol.read_day,
    ask: Callable[[str], list[Leg]] = flightradar24.legs_of,
) -> bool:
    """Read what is new. Returns whether everything worked; what was read is stored in any case."""
    days = [today - timedelta(days=offset) for offset in range(DAYS, 0, -1)]
    boards = boards_of([days[0] - timedelta(days=1), *days, today])
    numbers = {
        normal_callsign(record["flight_number"])
        for content in boards.values()
        for entries in content.values()
        for record in entries.values()
    }
    print(f"{len(numbers)} flight numbers on the boards since {days[0]}", flush=True)
    worked = True
    done = load_sources(root)
    for day in days:
        if not numbers or day.isoformat() in done:
            continue
        try:
            result = read_day(day, numbers, today)
        except adsb_lol.AdsbLolError as error:
            print(f"::error::adsb.lol {day}: {error}", flush=True)
            worked = False
            continue
        if result is None:
            print(f"adsb.lol has not published {day}", flush=True)
            continue
        legs, traces = result
        print(f"adsb.lol {day}: {traces:,} aircraft, {len(legs)} legs, {store_legs(root, legs)} new", flush=True)
        done.add(day.isoformat())
        write_text(root / LEGS / "sources", "".join(json.dumps({"day": item}) + "\n" for item in sorted(done)))

    missing = missing_numbers(boards, days, load_legs(root, [days[0] - timedelta(days=1), *days, today]))
    found: list[Leg] = []
    asked = 0
    try:
        for number in missing[:QUERIES]:
            found += ask(number)
            asked += 1
    except flightradar24.Flightradar24Error as error:
        # The archives are valid without it, so this is only a warning.
        print(f"::warning::Flightradar24 stopped answering: {error}", flush=True)
    finally:
        # It answers with a week of flights. Only those near the days looked at are kept.
        since = datetime.combine(days[0] - timedelta(days=1), datetime.min.time(), timezone.utc).timestamp()
        new = store_legs(root, [leg for leg in found if leg.start >= since])
        print(f"Flightradar24: {asked} of {len(missing)} numbers without an aircraft asked about, {new} new legs", flush=True)
    return worked
