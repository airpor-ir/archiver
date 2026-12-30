"""The day files under gregorian/ and jalali/, the readings log under readings/, and how an
observation of the board is merged into them.

A day file holds the flights scheduled on that day (Tehran time), keyed by their board ``id``, or by their
flight number at airports whose board has none (see :func:`assign_ids`)::

    {
      "arrivals":   {"IRC3790": {<record>, "first_seen": ..., "last_seen": ..., "gone_at": ..., "history": [...]}, ...},
      "departures": {...}
    }

The file under jalali/ is the same file under the Jalali date, so both calendars always agree
(and git stores the content once).

A readings file lists every successful reading of the board made on that day, one JSON object per
line. It is what makes ``last_seen`` exact without rewriting every flight at every reading: while a
flight is on the board its ``last_seen`` and ``gone_at`` are ``null``, and at the first reading that
no longer shows it, ``gone_at`` is set to that reading and ``last_seen`` to the reading before it.
A flight that is only missing from a reading that is not trusted (see ``SHRINK_RATIO``) gets its
``last_seen`` right away, and ``gone_at`` once the next trusted reading does not show it either.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import jdatetime

from .flight import DIRECTIONS, META_FIELDS, Board, Record, Row, flight_day

GREGORIAN = "gregorian"
JALALI = "jalali"
CALENDARS = (GREGORIAN, JALALI)
READINGS = "readings"

TEHRAN = ZoneInfo("Asia/Tehran")

# Day files whose flights are checked for having left the board, relative to the reading's day. The boards
# show today's and tomorrow's flights, and Kish also those of the last three days.
GONE_WINDOW = range(-5, 4)

# A reading that shows fewer than this share of the previous reading's flights is not trusted to
# mark the missing ones as gone: a half-empty answer must not end every flight at once.
# The next reading is compared with this one, so a real drop is only confirmed one reading late.
SHRINK_RATIO = 0.5
SHRINK_MIN_FLIGHTS = 1

# How far apart two scheduled times of a flight number can be and still be the same flight, moved.
SAME_FLIGHT = timedelta(hours=6)

Day = dict[str, dict[str, Record]]
Reading = dict[str, Any]


def date_key(day: date, calendar: str) -> str:
    """The ``YYYY/MM/DD`` key of a Gregorian date in a calendar, which is also its path under that calendar."""
    if calendar == JALALI:
        day = jdatetime.date.fromgregorian(date=day)
    return f"{day.year:04d}/{day.month:02d}/{day.day:02d}"


def parse_key(key: str, calendar: str) -> date:
    """The Gregorian date of a ``YYYY/MM/DD`` key in a calendar."""
    year, month, day = (int(part) for part in key.split("/"))
    if calendar == JALALI:
        return jdatetime.date(year, month, day).togregorian()
    return date(year, month, day)


def timestamp(moment: datetime) -> str:
    """A moment as Tehran local time with its offset, to the second: ``2026-12-09T14:32:05+03:30``."""
    return moment.astimezone(TEHRAN).replace(microsecond=0).isoformat()


def tehran_day(moment: datetime) -> date:
    return moment.astimezone(TEHRAN).date()


def empty_day() -> Day:
    return {direction: {} for direction in DIRECTIONS}


def dump_day(day: Day) -> str:
    ordered = {direction: dict(sorted(day.get(direction, {}).items(), key=_entry_order)) for direction in DIRECTIONS}
    return json.dumps(ordered, indent=2, ensure_ascii=False) + "\n"


def dump_reading(reading: Reading) -> str:
    return json.dumps(reading, ensure_ascii=False) + "\n"


def _entry_order(item: tuple[str, Record]) -> tuple[str, int, str]:
    flight_id, record = item
    return (record.get("scheduled") or "", int(flight_id) if flight_id.isdigit() else 0, flight_id)


def write_text(path: Path, text: str) -> bool:
    """Write a file unless it already holds exactly this text. Returns whether it was written."""
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    temporary.replace(path)
    return True


def dated_files(base: Path, calendar: str) -> list[date]:
    """The Gregorian dates of the ``YYYY/MM/DD`` files under ``base``, oldest first."""
    found = []
    for path in base.glob("[0-9][0-9][0-9][0-9]/[0-9][0-9]/[0-9][0-9]"):
        if path.is_file():
            found.append(parse_key(path.relative_to(base).as_posix(), calendar))
    return sorted(found)


class Archive:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    # --- day files ---

    def day_path(self, day: date, calendar: str = GREGORIAN) -> Path:
        return self.root / calendar / date_key(day, calendar)

    def days(self, calendar: str = GREGORIAN) -> list[date]:
        """Every day that has a file in a calendar, as Gregorian dates, oldest first."""
        return dated_files(self.root / calendar, calendar)

    def load_day(self, day: date) -> Day:
        path = self.day_path(day)
        if not path.is_file():
            return empty_day()
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return {direction: dict(loaded.get(direction) or {}) for direction in DIRECTIONS}

    def write_day(self, day: date, content: Day) -> bool:
        """Write a day file in both calendars. Returns whether anything changed."""
        text = dump_day(content)
        changed = False
        for calendar in CALENDARS:
            changed |= write_text(self.day_path(day, calendar), text)
        return changed

    def iter_days(self) -> Iterator[tuple[date, Day]]:
        for day in self.days():
            yield day, self.load_day(day)

    # --- readings ---

    def readings_path(self, day: date, calendar: str = GREGORIAN) -> Path:
        return self.root / READINGS / calendar / date_key(day, calendar)

    def reading_days(self, calendar: str = GREGORIAN) -> list[date]:
        """Every day that has a readings file in a calendar, as Gregorian dates, oldest first."""
        return dated_files(self.root / READINGS / calendar, calendar)

    def load_readings(self, day: date) -> list[Reading]:
        path = self.readings_path(day)
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def first_reading_after(self, at: str) -> str | None:
        """The time of the first reading after a reading's time."""
        start = tehran_day(datetime.fromisoformat(at))
        for day in self.reading_days():
            if day >= start:
                for reading in self.load_readings(day):
                    # Readings are Tehran times with the same offset, so their text sorts in time order.
                    if reading["at"] > at:
                        return reading["at"]
        return None

    def last_reading(self) -> Reading | None:
        for day in reversed(self.reading_days()):
            readings = self.load_readings(day)
            if readings:
                return readings[-1]
        return None

    def add_reading(self, day: date, reading: Reading) -> None:
        """Append a reading to the readings file of a day, in both calendars."""
        path = self.readings_path(day)
        text = (path.read_text(encoding="utf-8") if path.is_file() else "") + dump_reading(reading)
        for calendar in CALENDARS:
            write_text(self.readings_path(day, calendar), text)


@dataclass
class Summary:
    """What one observation of the board changed."""

    seen: int = 0
    new: int = 0
    changed: int = 0
    returned: int = 0
    gone: int = 0
    shrunk: bool = False
    days: list[date] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        days = ", ".join(day.isoformat() for day in self.days) or "none"
        text = (
            f"{self.seen} flights on the board: {self.new} new, {self.changed} changed, "
            f"{self.returned} back on the board, {self.gone} gone (days: {days})"
        )
        if self.shrunk:
            text += "; the board shrank too much since the last reading, so no flight was marked as gone"
        if self.skipped:
            text += f"; skipped {len(self.skipped)} without a scheduled date: {', '.join(self.skipped)}"
        return text


def assign_ids(rows: list[Row], stored: dict[str, Record]) -> list[tuple[str, Record]]:
    """The rows of one day and direction with the ids they are stored under.

    A board without ids gets them from the flight number: ``IRC3790``, then ``IRC3790-2`` for the second flight
    with that number on the same day. A row is the stored flight with its number and scheduled time; if there
    is none, it is one from or to the same airport that this reading does not list otherwise and whose
    scheduled time is near, so a flight whose schedule moves stays one flight.
    """
    result: list[tuple[str, Record]] = [(row.id, row.record) for row in rows if row.id is not None]
    waiting: dict[str, list[Record]] = {}
    for row in rows:
        if row.id is None:
            waiting.setdefault(row.record["flight_number"], []).append(row.record)

    for number, records in waiting.items():
        free = {key: entry for key, entry in stored.items() if re.fullmatch(re.escape(number) + r"(-\d+)?", key)}
        taken = set(free)
        records.sort(key=lambda record: record["scheduled"])
        moved = []
        for record in records:
            same = [key for key, entry in free.items() if entry["scheduled"] == record["scheduled"]]
            if same:
                # The same number at the same time to two airports: prefer the one with the same airport.
                same.sort(key=lambda key: _place(free[key]) != _place(record))
                result.append((same[0], record))
                del free[same[0]]
            else:
                moved.append(record)
        for record in moved:
            near = [
                (gap, key) for key, entry in free.items()
                if _place(entry) == _place(record) and (gap := _apart(entry, record)) <= SAME_FLIGHT
            ]  # fmt: skip
            if near:
                key = min(near)[1]
                del free[key]
            else:
                count = 1
                while (key := number if count == 1 else f"{number}-{count}") in taken:
                    count += 1
                taken.add(key)
            result.append((key, record))
    return result


def _place(record: Record) -> str | None:
    return (record.get("airport") or {}).get("fa")


def _apart(one: Record, other: Record) -> timedelta:
    return abs(datetime.fromisoformat(one["scheduled"]) - datetime.fromisoformat(other["scheduled"]))


def observe(archive: Archive, board: Board, moment: datetime) -> Summary:
    """Merge one reading of the board into the day files and log it in the readings file.

    Flights are filed under their scheduled date, so a flight delayed past midnight stays in the day it was
    scheduled for. A stored flight that is no longer on the board is marked as gone, unless the board shrank so
    much that this reading is not trusted for it. Then only its ``last_seen`` is noted.
    """
    seen_at = timestamp(moment)
    today = tehran_day(moment)
    previous = archive.last_reading()
    summary = Summary()
    loaded: dict[date, Day] = {}
    touched: set[date] = set()
    present: set[tuple[date, str, str]] = set()

    def day_content(day: date) -> Day:
        if day not in loaded:
            loaded[day] = archive.load_day(day)
        return loaded[day]

    for direction in DIRECTIONS:
        by_day: dict[date, list[Row]] = {}
        for row in board[direction]:
            day = flight_day(row.record)
            if day is None:
                summary.skipped.append(f"{direction}/{row.id or row.record.get('flight_number')}")
                continue
            by_day.setdefault(day, []).append(row)
        for day, rows in by_day.items():
            entries = day_content(day)[direction]
            for flight_id, record in assign_ids(rows, entries):
                summary.seen += 1
                present.add((day, direction, flight_id))
                entry, status = merge(entries.get(flight_id), record, seen_at)
                entries[flight_id] = entry
                touched.add(day)
                if status == "new":
                    summary.new += 1
                elif status == "changed":
                    summary.changed += 1
                elif status == "returned":
                    summary.returned += 1

    counts = {direction: len(board[direction]) for direction in DIRECTIONS}
    before = sum(previous.get(direction, 0) for direction in DIRECTIONS) if previous else 0
    summary.shrunk = before >= SHRINK_MIN_FLIGHTS and sum(counts.values()) < before * SHRINK_RATIO

    last_reading = previous["at"] if previous else None
    for offset in GONE_WINDOW:
        day = today + timedelta(days=offset)
        if day not in loaded and not archive.day_path(day).is_file():
            continue
        content = day_content(day)
        for direction in DIRECTIONS:
            for flight_id, entry in content[direction].items():
                if entry.get("gone_at") is not None or (day, direction, flight_id) in present:
                    continue
                missed_since = entry.get("last_seen")
                if summary.shrunk:
                    if missed_since is None:
                        content[direction][flight_id] = leave(entry, last_reading, None)
                        touched.add(day)
                    continue
                if missed_since is not None and last_reading is not None:
                    # Already missing from the readings before this one, which were not trusted.
                    gone_at = archive.first_reading_after(missed_since) or seen_at
                    content[direction][flight_id] = leave(entry, missed_since, gone_at)
                else:
                    content[direction][flight_id] = leave(entry, last_reading, seen_at)
                touched.add(day)
                summary.gone += 1

    for day in sorted(touched):
        archive.write_day(day, loaded[day])
    archive.add_reading(today, {"at": seen_at, **counts})
    summary.days = sorted(touched)
    return summary


def _with_meta(record: Record, **meta: Any) -> Record:
    """A record followed by its bookkeeping fields, in their stored order."""
    fields = {key: value for key, value in record.items() if key not in META_FIELDS}
    values = {key: meta.get(key, record.get(key)) for key in META_FIELDS}
    values["history"] = list(values["history"] or [])
    return {**fields, **values}


def merge(previous: Record | None, record: Record, seen_at: str) -> tuple[Record, str]:
    """The stored entry of a flight seen on the board in ``record`` at ``seen_at``, and its status:
    ``new``, ``changed``, ``returned`` (it had been marked as gone) or ``same``.

    Every change is appended to ``history`` as ``{"at": <time>, "changes": {<field>: [<old>, <new>]}}``,
    so the state of the flight at any time it was on the board can be rebuilt in either direction.
    A flight coming back to the board clears ``last_seen`` and ``gone_at``, which history records too.
    """
    if previous is None:
        return _with_meta(record, first_seen=seen_at, last_seen=None, gone_at=None, history=[]), "new"

    old = {key: value for key, value in previous.items() if key not in META_FIELDS}
    changes: dict[str, list[Any]] = {}
    for key in list(record) + [key for key in old if key not in record]:
        before, after = old.get(key), record.get(key)
        if before != after:
            changes[key] = [before, after]

    returned = previous.get("gone_at") is not None
    if returned:
        changes["last_seen"] = [previous.get("last_seen"), None]
        changes["gone_at"] = [previous.get("gone_at"), None]

    history = list(previous.get("history") or [])
    if changes:
        history.append({"at": seen_at, "changes": changes})
    entry = _with_meta(
        record, first_seen=previous.get("first_seen") or seen_at, last_seen=None, gone_at=None, history=history
    )
    status = "returned" if returned else "changed" if changes else "same"
    return entry, status


def leave(entry: Record, last_reading: str | None, gone_at: str | None) -> Record:
    """A stored flight marked as gone at ``gone_at``, the first reading that no longer shows it.

    ``last_seen`` is the reading before, ``last_reading``. A flight stored before the readings log
    existed has no such reading and keeps the ``last_seen`` it had. ``gone_at`` is ``None`` while the
    reading that does not show the flight is not trusted.
    """
    last_seen = entry.get("last_seen")
    if last_reading is not None:
        first_seen = entry.get("first_seen")
        # Readings are Tehran times with the same offset, so their text sorts in time order.
        last_seen = max(last_reading, first_seen) if first_seen else last_reading
    return _with_meta(entry, last_seen=last_seen, gone_at=gone_at)
