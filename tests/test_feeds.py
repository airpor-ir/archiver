import json
import xml.etree.ElementTree as ET
from datetime import date

import pytest

from board_archive.airports import airports
from board_archive.feeds import flight_events, write_feeds
from board_archive.flight import make_record

DAY = date(2026, 12, 30)


def status(en):
    return {"en": en, "fa": None} if en else None


def flight(*steps, **fields):
    """A flight first seen on time at 08:00 and then changed by each ``(HH:MM, {field: value})``."""
    state = make_record(
        "departures", flight_number="IRM1051", airline=status("Mahan Air"), airport=status("Tehran"),
        scheduled="2026-12-30T16:00:00", dispatch_status=status("On Time"), **fields,
    )  # fmt: skip
    history = []
    for clock, changes in steps:
        history.append({"at": f"2026-12-30T{clock}:00+03:30", "changes": {k: [state[k], v] for k, v in changes.items()}})
        state.update(changes)
    return {**state, "first_seen": "2026-12-30T08:00:00+03:30", "last_seen": None, "gone_at": None, "history": history}


def kinds(*steps):
    return [event.kind for event in flight_events("departures", flight(*steps))]


DELAY = {"dispatch_status": status("Delayed"), "estimated": "2026-12-30T17:00:00"}
LEFT = {"dispatch_status": status("Departed"), "actual": "2026-12-30T17:05:00"}


def test_events():
    assert kinds(("12:00", DELAY), ("17:10", LEFT)) == ["listed", "delayed", "departed"]
    assert kinds(("12:00", {"dispatch_status": status("Cancelled")})) == ["listed", "cancelled"]
    assert kinds(("12:00", DELAY), ("13:00", {"dispatch_status": status("On Time"), "estimated": None}))[-1] == "back-on-time"


def test_a_delay_is_not_over_when_the_board_stops_showing_it():
    # fids.airport.ir replaces "delayed 17:00" by "boarding" and later by the departure.
    boarding = {"dispatch_status": None, "estimated": None, "remark": status("Boarding")}
    assert kinds(("12:00", DELAY), ("16:40", boarding), ("17:10", LEFT)) == ["listed", "delayed", "boarding", "departed"]


@pytest.mark.parametrize("iata", ["MHD", "SRY"])
def test_files(make_archive, tmp_path, iata):
    archive, airport, out = make_archive(iata), airports()[iata], tmp_path / "site"
    if iata == "MHD":
        archive.write_day(
            DAY, {"arrivals": {}, "departures": {"IRM1051": flight(("12:00", DELAY))}}
        )
        archive.add_reading(
            DAY, {"at": "2026-12-30T12:00:00+03:30", "arrivals": 0, "departures": 1}
        )
    write_feeds(archive, airport, out)
    items = ET.parse(out / "feed.xml").findall("channel/item")
    index = json.loads((out / "feeds/index.json").read_text())
    if iata == "SRY":
        assert items == [] and index == {"flights": [], "airlines": [], "airports": []}
        return
    assert [item.findtext("title") for item in items] == ["IRM1051 to Tehran delayed 1h, now 17:00"]
    assert items[0].findtext("link").startswith("https://github.com/airpor-ir/mhd-archive/blob/main/gregorian/2026/12/30?")
    live = ET.parse(out / "feeds/live.xml").findall("channel/item")
    assert live[0].findtext("title") == "🟠 IRM1051 MHD → Tehran · delayed 1h"
    assert [entry["path"] for entry in index["airlines"]] == ["feeds/airlines/IRM.xml"]
    assert all((out / entry["path"]).is_file() for entries in index.values() for entry in entries)
