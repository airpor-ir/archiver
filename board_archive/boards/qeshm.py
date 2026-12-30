"""The board of Qeshm International Airport, which https://padmco.com/arrivals/ shows in a frame.

The frame is served from a plain address and fills its table from ``Read_Arrival`` and ``Read_Departure``, which have
today's flights, also those that are done, and tomorrow's. Flights are numbered.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from ..airports import Airport
from ..flight import Board, Record, Row, bilingual, local, make_record
from ..http import LayoutError, fetch

URL = "http://185.145.187.7:8080/en-US/Airports/Fids/Read_{name}"
TEHRAN = ZoneInfo("Asia/Tehran")

STATUSES = {"landed": "Arrived", "departed": "Departed", "on time": "On Time", "canceled": "Cancelled", "delay": "Delayed"}


def read(airport: Airport, moment: datetime, timeout: float = 30.0) -> Board:
    return {
        direction: fetch(
            URL.format(name=name),
            lambda text, direction=direction: parse(direction, text),
            data={"page": 1, "pageSize": 500},
            headers={"X-Requested-With": "XMLHttpRequest"},
            timeout=timeout,
        )
        for direction, name in (("arrivals", "Arrival"), ("departures", "Departure"))
    }


def parse(direction: str, text: str) -> list[Row]:
    try:
        answer = json.loads(text)
        rows = [Row(str(row["Id"]), _record(direction, row)) for row in answer["Data"]]
    except (KeyError, TypeError, ValueError) as error:
        raise LayoutError(f"the flights could not be read: {error!r}") from None
    if len(rows) != answer.get("Total"):
        raise LayoutError(f"{len(rows)} of {answer.get('Total')} flights in the answer")
    return rows


def _moment(text: str | None) -> str | None:
    """``/Date(1798620300000)/``, the milliseconds since 1970, as Tehran time."""
    match = re.fullmatch(r"/Date\((-?\d+)\)/", text or "")
    return local(datetime.fromtimestamp(int(match[1]) / 1000, TEHRAN)) if match else None


def _record(direction: str, row: dict[str, Any]) -> Record:
    scheduled = _moment(row["ET"])
    if scheduled is None:
        raise ValueError(f"no scheduled time in {row['ET']!r}")
    shown = " ".join((row.get("FIDSStatusStrEn") or "").split())
    status = STATUSES.get(shown.lower(), shown)
    # The board calls it the actual time, but a flight that is still to come has one too.
    done = status in ("Arrived", "Departed")
    at = _moment(row.get("AT"))
    return make_record(
        direction,
        flight_number=row["FlightNo"].strip().upper(),
        airline=bilingual(row.get("AirlineName"), row.get("AirlinePersianName")),
        airport=bilingual(row.get("CityName"), row.get("AirportPersianName")),
        scheduled=scheduled,
        estimated=None if done or at == scheduled else at,
        actual=at if done else None,
        dispatch_status=bilingual(status, row.get("FIDSStatusStrFa")),
        remark=bilingual(None, row.get("FIDSDescription") or row.get("Description")),
        board_status=bilingual(shown, row.get("FIDSStatusStrFa")),
        board_registration=row.get("RegistrationCode"),
    )
