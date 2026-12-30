"""The archive's flight record, the same for every board.

Names and statuses are ``{"en": ..., "fa": ...}``. Times are local (Tehran) ``YYYY-MM-DDTHH:MM:SS``. Empty values
are ``null``. ``dispatch_status`` and ``remark`` use one vocabulary for all airports, the one of the IKA archive;
``board_status`` keeps the board's own words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from .names import clean

DIRECTIONS = ("arrivals", "departures")

# Fields that differ by language.
TEXT_FIELDS = ("airline", "airport", "dispatch_status", "remark", "board_status")

_COMMON = (
    "flight_number", "airline", "airport", "flight_type", "scheduled", "estimated", "actual",
    "dispatch_status", "remark", "board_status",
)  # fmt: skip
_AIRCRAFT = ("board_registration", "board_aircraft")

# The fields of each direction, in the order they are stored.
FIELDS = {
    "arrivals": (*_COMMON, "belt", *_AIRCRAFT),
    "departures": (*_COMMON, "gate", "check_in_text", "id_control", *_AIRCRAFT),
}

# Bookkeeping fields the archive adds to every record.
META_FIELDS = ("first_seen", "last_seen", "gone_at", "history")

Record = dict[str, Any]


@dataclass(frozen=True)
class Row:
    """One flight of one reading. ``id`` is ``None`` if the board does not number its flights."""

    id: str | None
    record: Record


# {"arrivals": [Row, ...], "departures": [Row, ...]}
Board = dict[str, list[Row]]


def make_record(direction: str, **values: Any) -> Record:
    """A record with every field of its direction, in order. Unknown fields are a mistake."""
    unknown = set(values) - set(FIELDS[direction])
    if unknown:
        raise ValueError(f"unknown fields {sorted(unknown)}")
    return {name: values.get(name) or None for name in FIELDS[direction]}


def bilingual(en: str | None, fa: str | None) -> dict[str, str | None] | None:
    en, fa = clean(en) or None, clean(fa) or None
    return {"en": en, "fa": fa} if en or fa else None


def local(moment: datetime) -> str:
    return moment.replace(tzinfo=None).isoformat(timespec="seconds")


def clock(text: str | None) -> time | None:
    """The first ``HH:MM`` in a text. ``24:00`` and other impossible times are none."""
    match = re.search(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", text or "")
    if not match or int(match[1]) > 23 or int(match[2]) > 59:
        return None
    return time(int(match[1]), int(match[2]))


def near(scheduled: datetime, at: time | None) -> str | None:
    """A time of day that belongs to a flight, on the day that puts it nearest to the scheduled time.

    The boards give the estimated and actual times without a date. A flight of 23:50 that left at 00:20 left
    on the next day. One that is more than 12 hours late comes out a day early; the boards do not say more.
    """
    if at is None:
        return None
    moments = [datetime.combine(scheduled.date() + timedelta(days=offset), at) for offset in (-1, 0, 1)]
    # Late is likelier than early, so a tie goes to the later one.
    return local(min(moments, key=lambda moment: (abs(moment - scheduled), -moment.timestamp())))


def flight_day(record: Record) -> date | None:
    """The scheduled date of a flight, which decides the day file it is stored in."""
    try:
        return datetime.fromisoformat(record["scheduled"]).date()
    except (KeyError, TypeError, ValueError):
        return None


# --- helpers shared by the feeds and the aircraft ------------------------------------------------


def english(value: Any) -> str:
    return ((value.get("en") if isinstance(value, dict) else value) or "").lower()


def is_cancelled(record: Record) -> bool:
    return "cancel" in english(record.get("dispatch_status"))


def is_diverted(record: Record) -> bool:
    return "divert" in english(record.get("dispatch_status")) + english(record.get("remark"))


def airline_code(record: Record) -> str:
    """The airline of a flight as the letters of its flight number (``IRB9791`` -> ``IRB``)."""
    match = re.match(r"[A-Z]{3}(?=\d)|[A-Z0-9]{2}(?=\d)", (record.get("flight_number") or "").upper())
    return match.group(0) if match else "?"
