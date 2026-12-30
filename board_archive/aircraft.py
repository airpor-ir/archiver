"""Which aircraft flew each flight.

Two sources, in this order:

1. **Mehrabad's board.** fids.airport.ir has a registration column, and Mehrabad fills it for nearly every flight
   that is done. A flight to or from Tehran at another airport is on Mehrabad's board too, under the same number,
   so its aircraft is known from there if the number, both airports and the times fit (see :func:`other_end`).
   The other airports leave the column empty or fill it carelessly: on 2026-12-30 Flightradar24 agreed with all 14
   of Mehrabad's registrations it could be compared with, and with 5 of 9 of Mashhad's, which gave one
   aircraft for every flight of an airline. Those stay in the day files (``board_registration``) and are not used.
2. **Networks that hear aircraft.** The ``legs`` files of the archiver repository hold what adsb.lol and
   Flightradar24 heard of the flights on all the boards (see ``gather``). They are matched by the callsign the
   aircraft broadcast near the time on the board.

A flight without any of them gets no aircraft: nothing is guessed from a schedule or from the return flight.

The result is kept apart from the day files, under ``aircraft/``, in both calendars::

    {"arrivals": {"IRM1051": {"flight_number": "IRM1051", "registration": "EP-MOH", "type": null, "icao24": "7335e8",
                              "tracked_from": null, "tracked_to": null, "sources": ["board THR"]}}, "departures": {...}}
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .airports import OWNER, Airport, airports
from .flight import DIRECTIONS, Record, is_cancelled
from .http import user_agent
from .names import city_code
from .store import CALENDARS, GREGORIAN, TEHRAN, Archive, Day, date_key, empty_day, timestamp, write_text

AIRCRAFT = "aircraft"
LEGS = "legs"
RAW = "https://raw.githubusercontent.com"

DAYS = 7  # how many days back flights are matched; the legs of a day arrive a day or more later

# How far a tracked leg may be from the flight's time at the airport, in seconds. An arrival is heard before
# it lands and a departure after it leaves, at most one long flight away. The board's time can be off.
MAX_FLIGHT = 14 * 3600.0
SLACK = 3 * 3600.0

# The airports whose board is right about the aircraft.
TRUSTED = frozenset({"THR"})

# The time between the two ends of a domestic flight, in seconds, with some slack for the boards' times.
DOMESTIC = (10 * 60.0, 4 * 3600.0)

Key = tuple[date, str, str]


class AircraftError(Exception):
    """A file of another repository could not be read."""


@dataclass(frozen=True)
class Leg:
    """One aircraft heard with one callsign, from ``start`` to ``end`` (Unix time)."""

    callsign: str
    icao24: str
    registration: str | None
    type: str | None
    start: float
    end: float
    source: str
    # The airports (IATA), if the source knows them, and whether it saw the aircraft land.
    origin: str | None = None
    destination: str | None = None
    landed: bool | None = None


# --- names -------------------------------------------------------------------------------------


def normal_callsign(text: str | None) -> str:
    """A callsign or flight number without padding: ``IRM076 `` and ``IRM76`` are the same flight."""
    return re.sub(r"^([A-Z]{3})0+(?=\d)", r"\1", (text or "").strip().upper())


def iranian_registration(icao24: str) -> str | None:
    """The registration of an Iranian aircraft from its transponder address, or ``None`` for others.

    Iran numbers its addresses by the three letters after ``EP-``, five bits each (A is 1), so
    ``732543`` is EP-IJC. This names the aircraft that adsb.lol's own database does not know.
    """
    try:
        value = int(icao24, 16) - 0x730000
    except ValueError:
        return None
    letters = (value >> 10, (value >> 5) & 31, value & 31)
    if not 0 <= value < 0x8000 or not all(1 <= letter <= 26 for letter in letters):
        return None
    return "EP-" + "".join(chr(ord("A") + letter - 1) for letter in letters)


def iranian_address(registration: str | None) -> str | None:
    """The transponder address of an Iranian aircraft: the reverse of ``iranian_registration``."""
    if not re.fullmatch(r"EP-[A-Z]{3}", registration or ""):
        return None
    first, second, third = (ord(letter) - ord("A") + 1 for letter in registration[3:])
    return f"{0x730000 + (first << 10) + (second << 5) + third:06x}"


# --- matching legs -----------------------------------------------------------------------------


def flight_moment(record: Record) -> float | None:
    """When a flight was at the airport (Unix time), by the best time the board gave."""
    for name in ("actual", "estimated", "scheduled"):
        try:
            return datetime.fromisoformat(record[name]).replace(tzinfo=TEHRAN).timestamp()
        except (KeyError, TypeError, ValueError):
            continue
    return None


def distance(airport: Airport, direction: str, moment: float, leg: Leg) -> float | None:
    """The time between a flight at the airport and a leg, or ``None`` if they cannot be the same flight."""
    arrival = direction == "arrivals"
    if (leg.destination if arrival else leg.origin) not in (airport.iata, None):
        return None
    if arrival:
        possible = leg.start >= moment - MAX_FLIGHT and leg.end <= moment + SLACK
        gap = abs(moment - leg.end)
    else:
        possible = leg.end <= moment + MAX_FLIGHT and leg.start >= moment - SLACK
        gap = abs(leg.start - moment)
    # A source that saw this end of the flight gives its time there, so it must be close.
    if leg.landed is not None and (leg.landed or not arrival) and gap > SLACK:
        return None
    return gap if possible else None


def match(airport: Airport, flights: dict[Key, Record], legs: Iterable[Leg]) -> dict[Key, list[Leg]]:
    """The legs of each flight that was heard, all of one aircraft, the nearest first.

    Some numbers fly twice a day, so a leg goes to the nearest flight with its number. If two aircraft are
    left for one flight, the nearest one is taken.
    """
    by_number: dict[str, list[tuple[Key, float]]] = defaultdict(list)
    for key, record in flights.items():
        moment = flight_moment(record)
        if moment is not None and record.get("flight_number") and not is_cancelled(record):
            by_number[normal_callsign(record["flight_number"])].append((key, moment))
    heard: dict[Key, list[tuple[float, Leg]]] = defaultdict(list)
    for leg in legs:
        near = [
            (gap, key) for key, moment in by_number.get(leg.callsign, [])
            if (gap := distance(airport, key[1], moment, leg)) is not None
        ]  # fmt: skip
        if near:
            gap, key = min(near)
            heard[key].append((gap, leg))
    found = {}
    for key, candidates in heard.items():
        candidates.sort(key=lambda item: item[0])
        found[key] = [leg for _, leg in candidates if leg.icao24 == candidates[0][1].icao24]
    return found


# --- the other end -----------------------------------------------------------------------------


def other_airport(record: Record) -> Airport | None:
    """The airport at the other end of a flight, if it has an archive here."""
    return airports().get(city_code((record.get("airport") or {}).get("fa")) or "")


def other_end(airport: Airport, direction: str, record: Record, there: Iterable[Record]) -> Record | None:
    """A flight as the board at its other end has it, if that board names the aircraft.

    ``there`` are the flights of the opposite direction there. It must have the same number and name this
    airport as its other end, and the arrival must be a domestic flight's length after the departure, by the best
    time each board has. The scheduled times alone do not fit: after a change one board may show the old
    one, so that a flight seems to arrive before it leaves.
    """
    number, moment = normal_callsign(record["flight_number"]), flight_moment(record)
    found = []
    for other in there:
        if normal_callsign(other.get("flight_number")) != number or not other.get("board_registration"):
            continue
        if city_code((other.get("airport") or {}).get("fa")) != airport.iata or is_cancelled(other):
            continue
        at = flight_moment(other)
        if at is None or moment is None:
            continue
        length = moment - at if direction == "arrivals" else at - moment
        if DOMESTIC[0] <= length <= DOMESTIC[1]:
            found.append((length, other))
    return min(found, key=lambda item: item[0])[1] if found else None


def named_by_board(
    airport: Airport, key: Key, record: Record, day_of: Callable[[Airport, date], Day]
) -> tuple[str, str] | None:
    """The registration a trusted board gives a flight, and that airport's code."""
    day, direction, _ = key
    if airport.iata in TRUSTED:
        return (record["board_registration"], airport.iata) if record.get("board_registration") else None
    other = other_airport(record)
    if other is None or other.iata not in TRUSTED:
        return None
    opposite = DIRECTIONS[1 - DIRECTIONS.index(direction)]
    # The other end is some hours away, so on this day or, around midnight or after a change, on one next to it.
    nearby = (day - timedelta(days=1), day, day + timedelta(days=1))
    there = [item for when in nearby for item in day_of(other, when)[opposite].values()]
    found = other_end(airport, direction, record, there)
    return (found["board_registration"], other.iata) if found else None


# --- files -------------------------------------------------------------------------------------


def aircraft_path(archive: Archive, day: date, calendar: str = GREGORIAN) -> Path:
    return archive.root / AIRCRAFT / calendar / date_key(day, calendar)


def load_aircraft(archive: Archive, day: date) -> Day:
    """The aircraft of a day's flights, keyed like its day file. Flights without one are missing."""
    path = aircraft_path(archive, day)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else empty_day()


def fetch_raw(repo: str, path: str, *, timeout: float = 30.0) -> str | None:
    """A file on the main branch of a repository of the organization, or ``None`` if there is none."""
    url = f"{RAW}/{OWNER}/{repo}/main/{path}"
    for attempt in range(5):
        # A connection that was refused needs a moment: 0, 2, 4, 8, 16 seconds.
        time.sleep(2**attempt if attempt else 0)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": user_agent()})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            failure: Exception = error
        except OSError as error:
            failure = error
    raise AircraftError(f"{url}: {failure}")


def fetch_day(airport: Airport, day: date) -> Day:
    text = fetch_raw(airport.repo, f"{GREGORIAN}/{date_key(day, GREGORIAN)}")
    return json.loads(text) if text else empty_day()


def dump_legs(legs: Iterable[Leg]) -> str:
    lines = sorted({json.dumps(asdict(leg)) for leg in legs})
    return "".join(line + "\n" for line in lines)


def parse_legs(text: str | None) -> list[Leg]:
    return [Leg(**json.loads(line)) for line in (text or "").splitlines() if line.strip()]


def fetch_legs(day: date) -> list[Leg]:
    return parse_legs(fetch_raw("archiver", f"{LEGS}/{date_key(day, GREGORIAN)}"))


def _named(record: Record, registration: str, source: str) -> Record:
    return {
        "flight_number": record["flight_number"],
        "registration": registration,
        "type": None,
        "icao24": iranian_address(registration),
        "tracked_from": None,
        "tracked_to": None,
        "sources": [source],
    }


def _heard(record: Record, legs: list[Leg]) -> Record:
    def moment(value: float) -> str:
        return timestamp(datetime.fromtimestamp(value, timezone.utc))

    return {
        "flight_number": record["flight_number"],
        "registration": next((leg.registration for leg in legs if leg.registration), None),
        "type": next((leg.type for leg in legs if leg.type), None),
        "icao24": legs[0].icao24,
        "tracked_from": moment(min(leg.start for leg in legs)),
        "tracked_to": moment(max(leg.end for leg in legs)),
        "sources": sorted({leg.source for leg in legs}),
    }


def update(
    archive: Archive,
    airport: Airport,
    today: date,
    *,
    days: int = DAYS,
    day_of: Callable[[Airport, date], Day] = fetch_day,
    legs_of: Callable[[date], list[Leg]] = fetch_legs,
) -> str:
    """Match the flights of the last days. Returns what it found.

    Everything is matched again each time, since a board may name an aircraft late. What an earlier run
    found is kept if its source no longer has it.
    """
    span = [today - timedelta(days=offset) for offset in range(days, -1, -1)]
    span = [day for day in span if archive.day_path(day).is_file()]
    flights: dict[Key, Record] = {
        (day, direction, flight_id): record
        for day in span
        for direction, entries in archive.load_day(day).items()
        for flight_id, record in entries.items()
        if not is_cancelled(record)
    }
    if not flights:
        return "no flights to match"
    # A leg is filed under the UTC day it was heard, which may be a day off the board's.
    around = sorted({day + timedelta(days=offset) for day in span for offset in (-1, 0, 1)})
    heard = match(airport, flights, [leg for day in around if day <= today for leg in legs_of(day)])

    there: dict[tuple[str, date], Day] = {}

    def board_there(other: Airport, day: date) -> Day:
        if (other.iata, day) not in there:
            there[other.iata, day] = day_of(other, day)
        return there[other.iata, day]

    found: dict[Key, Record] = {}
    counts: dict[str, int] = defaultdict(int)
    for flight, record in flights.items():
        board = named_by_board(airport, flight, record, board_there)
        named = _named(record, board[0], f"board {board[1]}") if board else None
        legs = heard.get(flight)
        if named and legs and _heard(record, legs)["registration"] == named["registration"]:
            # Both agree: the network adds the type and the times.
            named = {**_heard(record, legs), "sources": sorted({*named["sources"], *_heard(record, legs)["sources"]})}
        if named or legs:
            found[flight] = named or _heard(record, legs or [])
            counts[found[flight]["sources"][0]] += 1

    for day in span:
        stored = load_aircraft(archive, day)
        content = empty_day()
        for (when, direction, flight_id), record in flights.items():
            if when != day:
                continue
            entry = found.get((when, direction, flight_id)) or stored[direction].get(flight_id)
            if entry and entry["flight_number"] == record["flight_number"]:
                content[direction][flight_id] = entry
        if content != stored:
            text = json.dumps(content, indent=2, ensure_ascii=False) + "\n"
            for calendar in CALENDARS:
                write_text(aircraft_path(archive, day, calendar), text)
    sources = ", ".join(f"{count} from {name}" for name, count in sorted(counts.items())) or "none"
    return f"{len(found)} of {len(flights)} flights since {span[0]} have an aircraft ({sources})"


def without_aircraft(
    airport: Airport, flights: dict[Key, Record], day_of: Callable[[Airport, date], Day]
) -> dict[Key, Record]:
    """The flights whose aircraft no board names."""
    return {
        key: record
        for key, record in flights.items()
        if not is_cancelled(record) and named_by_board(airport, key, record, day_of) is None
    }
