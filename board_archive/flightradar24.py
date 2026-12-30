"""Flights that adsb.lol did not hear, from Flightradar24's flight history.

Its website reads the recent flights of a flight number from ``flight/list.json``, about a week back, and that
address answers plain requests without a key. It is asked one number at a time and slowly. If Cloudflare blocks
the request, the lookup stops.

Only flights that Flightradar24 tracked are used: they carry the callsign the aircraft broadcast and an actual
departure. Planned flights, which only name a type, are not.
"""

from __future__ import annotations

import time
from typing import Any

from FlightRadarAPI import FlightRadarError
from FlightRadarAPI.request import APIClient

from .aircraft import Leg, normal_callsign

FLIGHTRADAR24 = "flightradar24"
URL = "https://api.flightradar24.com/common/v1/flight/list.json"
LIMIT = 60  # flights per answer
PAUSE = 3.0  # seconds between queries

# The airlines it lists under their two-letter code. The others are only found by the board's ICAO number.
CODES = {
    "IRA": "IR", "IRB": "B9", "IRC": "EP", "IRM": "W5", "QSM": "QB", "SHI": "IS", "IZG": "ZO", "CPN": "IV",
    "VRH": "VR", "MRJ": "JI", "TBZ": "I3", "TBN": "HH", "IRZ": "HZ", "KIS": "Y9", "IAW": "IA", "OMS": "OV",
}  # fmt: skip

_client = APIClient()


class Flightradar24Error(Exception):
    """Flightradar24 did not answer with a list of flights."""


def query_numbers(callsign: str) -> list[str]:
    """The numbers Flightradar24 may know a flight by, the board's own first."""
    code = CODES.get(callsign[:3])
    return [callsign] + ([code + callsign[3:]] if code else [])


def fetch(number: str, *, timeout: float = 30.0) -> list[dict[str, Any]]:
    """The recent flights with a number, newest first. Empty if Flightradar24 knows none."""
    time.sleep(PAUSE)
    params = {"query": number, "fetchBy": "flight", "page": 1, "limit": LIMIT}
    try:
        response = _client.request(URL, params=params, timeout=timeout)
    except (FlightRadarError, OSError) as error:
        raise Flightradar24Error(str(error)) from error
    try:
        return response.get_json_content()["result"]["response"]["data"] or []
    except (KeyError, TypeError, ValueError) as error:
        raise Flightradar24Error("no list of flights") from error


def _airport(flight: dict[str, Any], end: str) -> str | None:
    return (((flight.get("airport") or {}).get(end) or {}).get("code") or {}).get("iata")


def tracked_leg(flight: dict[str, Any]) -> Leg | None:
    """The leg of a flight that was tracked, or ``None`` for one that is only planned."""
    aircraft, real = flight.get("aircraft") or {}, flight["time"]["real"]
    callsign = normal_callsign(flight["identification"].get("callsign"))
    icao24, start = (aircraft.get("hex") or "").lower(), real.get("departure")
    if not callsign or not icao24 or not start:
        return None
    return Leg(
        callsign,
        icao24,
        aircraft.get("registration") or None,
        (aircraft.get("model") or {}).get("code") or None,
        float(start),
        # Without an arrival it was lost on the way. Then it is known from its departure only.
        float(real.get("arrival") or start),
        FLIGHTRADAR24,
        _airport(flight, "origin"),
        _airport(flight, "destination"),
        bool(real.get("arrival")),
    )


def legs_of(callsign: str) -> list[Leg]:
    """The tracked flights with a callsign in the last week."""
    for number in query_numbers(callsign):
        legs = [leg for flight in fetch(number) if (leg := tracked_leg(flight)) and leg.callsign == callsign]
        if legs:
            return legs
    return []
