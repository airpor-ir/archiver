"""The board of Kish International Airport, https://kishairport.ir.

Its page loads ``/api/flight-info``, which has every flight of about the last three days and of tomorrow, in
Persian and English, with every step of a flight and its time. Flights are numbered.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from ..airports import Airport
from ..flight import Board, Record, Row, bilingual, clock, local, make_record, near
from ..http import LayoutError, fetch

URL = "https://kishairport.ir/api/flight-info"

# The steps of a flight in English: what the archive calls them, and which time comes with them.
STATUSES = {
    "ON TIME": ("On Time", None),
    "DELAYED": ("Delayed", None),
    "DELAYED UNTIL": ("Delayed", "estimated"),
    "CANCELED": ("Cancelled", None),
    "CANCELLED": ("Cancelled", None),
    "DEPARTED": ("Departed", None),
    "LANDING": ("Arrived", None),
    "DIVERTED": ("Diverted", None),
}
REMARKS = {
    "ARRIVAL AT": ("Estimated Landing", "estimated"),
    "BAGGAGE CLOSED": ("Baggage Claim Closed", None),
    "CHECK IN": ("Check-in Now", None),
    "CHECK IN CLOSED": ("Check-in Closed", None),
    "ID CONTROL": ("ID Control", None),
    "GATE": ("Boarding", None),
    "GATE CLOSED": ("Gate Closed", None),
    "READY FOR DEPARTURE": ("Ready to Depart", None),
}


def read(airport: Airport, moment: datetime, timeout: float = 30.0) -> Board:
    return fetch(URL, parse, timeout=timeout, headers={"Accept": "application/json", "Referer": airport.page})


def parse(text: str) -> Board:
    try:
        data = json.loads(text)["data"]
        board: Board = {}
        for direction, name in (("arrivals", "arrival"), ("departures", "departure")):
            persian = {row["flightId"]: row for row in data["fa"][name]}
            board[direction] = [
                Row(str(row["flightId"]), _record(direction, row, persian.get(row["flightId"]) or {}))
                for row in data["en"][name]
                if not row.get("trash")
            ]
        return board
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise LayoutError(f"the flights could not be read: {error!r}") from None


def _joined(value: Any) -> str | None:
    # A list, or an object with the positions as keys when some are missing.
    items = value.values() if isinstance(value, dict) else value or []
    return ", ".join(str(item).strip() for item in items) or None


def _record(direction: str, en: dict[str, Any], fa: dict[str, Any]) -> Record:
    scheduled = datetime.fromisoformat(en["date"]).replace(tzinfo=None)
    persian = [step.get("message") for step in fa.get("status") or []]
    values: Record = {"board_status": bilingual(en.get("description"), fa.get("description"))}
    for number, step in enumerate(en.get("status") or []):
        words = step["message"]
        spoken = persian[number] if len(persian) == len(en["status"]) else None
        name = words.strip().upper()
        field = "dispatch_status" if name in STATUSES else "remark"
        called, time = (STATUSES.get(name) or REMARKS.get(name)) or (words, None)
        values[field] = bilingual(called, spoken)
        if time and step.get("params"):
            values[time] = near(scheduled, clock(str(step["params"][0]))) or values.get(time)
    if not values.get("estimated"):
        values["estimated"] = near(scheduled, clock(en.get("delayTime")))
    if english_name(values.get("dispatch_status")) in ("Departed", "Arrived"):
        values["actual"] = near(scheduled, clock(en.get("realTime")))
    if direction == "arrivals":
        values["belt"] = _joined(en.get("baggage"))
    else:
        values["gate"] = _joined(en.get("gate"))
        values["check_in_text"] = _joined(en.get("counter"))
        values["id_control"] = _joined(en.get("authenticate"))
    return make_record(
        direction,
        flight_number=f"{en.get('airlineIcao') or ''}{en['flightNumber']}".strip().upper(),
        airline=bilingual(en.get("airline"), fa.get("airline")),
        airport=bilingual(CITY_SPELLINGS.get(en.get("city") or "", en.get("city")), fa.get("city")),
        scheduled=local(scheduled),
        **values,
    )


# So that a city has one name in every archive.
CITY_SPELLINGS = {"Ahwaz": "Ahvaz", "Emam Khomeini": "Tehran Imam Khomeini"}


def english_name(value: dict[str, str | None] | None) -> str | None:
    return (value or {}).get("en")
