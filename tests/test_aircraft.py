import io
import json
import urllib.error
from datetime import date, datetime

import pytest

from board_archive import aircraft
from board_archive.aircraft import (
    AircraftError,
    Leg,
    distance,
    dump_legs,
    iranian_address,
    iranian_registration,
    load_aircraft,
    match,
    normal_callsign,
    parse_legs,
    update,
)
from board_archive.airports import airports
from board_archive.flight import DIRECTIONS, make_record
from board_archive.flightradar24 import query_numbers, tracked_leg
from board_archive.gather import gather, load_legs
from board_archive.store import TEHRAN, empty_day
from board_archive.verify import verify

DAY = date(2026, 12, 30)
MHD, THR, SYZ = (airports()[code] for code in ("MHD", "THR", "SYZ"))


def flight(direction, number, place, scheduled, actual=None, **fields):
    record = make_record(
        direction,
        flight_number=number,
        airport={"en": None, "fa": place},
        scheduled=f"2026-12-30T{scheduled}:00",
        actual=f"2026-12-30T{actual}:00" if actual else None,
        **fields,
    )
    return {**record, "first_seen": "2026-12-30T00:00:00+03:30", "last_seen": None, "gone_at": None, "history": []}


def day(arrivals=(), departures=()):
    return {
        direction: {record["flight_number"]: record for record in records}
        for direction, records in zip(DIRECTIONS, (arrivals, departures))
    }


def unix(clock):
    return datetime.fromisoformat(f"2026-12-30T{clock}:00").replace(tzinfo=TEHRAN).timestamp()


def leg(number, start, end, source="adsb.lol", registration="EP-MOH", **ends):
    return Leg(number, iranian_address(registration), registration, "RJ1H", unix(start), unix(end), source, **ends)


def run(archive, airport, content, boards=None, legs=()):
    archive.write_day(DAY, content)
    text = update(
        archive, airport, DAY,
        day_of=lambda other, when: (boards or {}).get((other.iata, when), empty_day()),
        legs_of=lambda when: list(legs) if when == DAY else [],
    )  # fmt: skip
    assert verify(archive).errors == []
    return load_aircraft(archive, DAY), text


def test_addresses():
    assert iranian_registration("732543") == "EP-IJC" and iranian_address("EP-IJC") == "732543"
    assert iranian_address("TC-JJK") is None and iranian_registration("4b1234") is None
    assert normal_callsign("IRM076 ") == "IRM76"


def test_mehrabad_names_its_own_flights(make_archive):
    content = day(departures=[flight("departures", "KIS7067", "مشهد", "10:35", "11:38", board_registration="EP-LCK")])
    found, _ = run(make_archive("THR"), THR, content)
    assert found["departures"]["KIS7067"]["registration"] == "EP-LCK"
    assert found["departures"]["KIS7067"]["sources"] == ["board THR"]


def test_the_other_end_names_a_flight(make_archive):
    # As on 2026-12-30: Mashhad still showed the old schedule, before the one Mehrabad had for the departure.
    here = day(arrivals=[flight("arrivals", "KIS7067", "تهران", "08:15", "12:39")])
    there = day(departures=[flight("departures", "KIS7067", "مشهد", "10:35", "11:38", board_registration="EP-LCK")])
    found, _ = run(make_archive(), MHD, here, {("THR", DAY): there})
    assert found["arrivals"]["KIS7067"]["registration"] == "EP-LCK"


def test_the_other_end_must_fit(make_archive):
    here = day(arrivals=[flight("arrivals", "KIS7067", "تهران", "08:15", "12:39")])
    for other in (
        flight("departures", "KIS7067", "شیراز", "10:35", "11:38", board_registration="EP-LCK"),  # to another place
        flight("departures", "KIS7067", "مشهد", "10:35", "13:38", board_registration="EP-LCK"),  # left after it landed
        flight("departures", "KIS7067", "مشهد", "05:00", "05:10", board_registration="EP-LCK"),  # too long before
        flight("departures", "KIS7068", "مشهد", "10:35", "11:38", board_registration="EP-LCK"),  # another number
    ):
        found, _ = run(make_archive(), MHD, here, {("THR", DAY): day(departures=[other])})
        assert found == empty_day()


def test_other_boards_are_not_believed(make_archive):
    here = day(arrivals=[flight("arrivals", "PYA2375", "اهواز", "14:00", "15:10", board_registration="EP-PUN")])
    found, _ = run(make_archive(), MHD, here)
    assert found == empty_day()
    legs = [leg("PYA2375", "13:25", "14:30", "flightradar24", "EP-PUO")]
    assert run(make_archive(), MHD, here, legs=legs)[0]["arrivals"]["PYA2375"]["registration"] == "EP-PUO"


def test_board_and_network_agree(make_archive):
    content = day(departures=[flight("departures", "IRM1051", "کرمان", "08:20", "08:46", board_registration="EP-MOH")])
    found, _ = run(make_archive("THR"), THR, content, legs=[leg("IRM1051", "08:50", "10:00")])
    record = found["departures"]["IRM1051"]
    assert record["type"] == "RJ1H" and record["sources"] == ["adsb.lol", "board THR"] and record["tracked_from"]


def test_legs_to_another_airport_do_not_fit():
    departure = {(DAY, "departures", "RAI1"): flight("departures", "RAI1", "تهران", "10:00", "10:05")}
    ends = {"origin": "SYZ", "destination": "THR", "landed": True}
    assert match(SYZ, departure, [leg("RAI1", "10:06", "11:30", **ends)])
    assert not match(MHD, departure, [leg("RAI1", "10:06", "11:30", **ends)])
    # A source that saw the departure gives its time, so it must be close.
    assert distance(SYZ, "departures", unix("10:05"), leg("RAI1", "14:00", "15:00", **ends)) is None
    assert distance(SYZ, "arrivals", unix("10:05"), leg("RAI1", "01:00", "02:00", **{**ends, "destination": "SYZ"})) is None


def test_cancelled_flights_get_none(make_archive):
    gone = flight("departures", "IRM1", "مشهد", "08:00", dispatch_status={"en": "Cancelled", "fa": "باطل شد"},
                  board_registration="EP-MOH")  # fmt: skip
    assert run(make_archive("THR"), THR, day(departures=[gone]), legs=[leg("IRM1", "08:00", "09:00")])[0] == empty_day()


def test_what_was_found_is_kept(make_archive):
    archive = make_archive()
    content = day(departures=[flight("departures", "IRM5", "شیراز", "08:00", "08:05")])
    first, _ = run(archive, MHD, content, legs=[leg("IRM5", "08:10", "09:00")])
    assert first["departures"] and run(archive, MHD, content)[0] == first


def test_legs_survive_their_file():
    legs = [leg("IRM5", "08:10", "09:00"), leg("IRM5", "08:10", "09:00"), leg("RAI1", "10:06", "11:30", landed=True)]
    assert sorted(parse_legs(dump_legs(legs)), key=lambda item: item.callsign) == [legs[0], legs[2]]
    assert parse_legs(None) == []


def test_flightradar24_answers():
    planned = {"identification": {"callsign": None}, "aircraft": None, "time": {"real": {"departure": None, "arrival": None}}}
    assert tracked_leg(planned) is None
    tracked = {
        "identification": {"callsign": "KIS7067"},
        "aircraft": {"hex": "7331A3", "registration": "EP-LCK", "model": {"code": "MD82"}},
        "airport": {"origin": {"code": {"iata": "THR"}}, "destination": None},
        "time": {"real": {"departure": 100, "arrival": None}},
    }
    found = tracked_leg(tracked)
    assert (found.origin, found.destination, found.landed, found.end) == ("THR", None, False, 100.0)
    assert query_numbers("IRM1051") == ["IRM1051", "W51051"] and query_numbers("PYA2312") == ["PYA2312"]


def test_gather_reads_once_and_asks_only_about_the_rest(tmp_path):
    today = date(2026, 12, 31)
    boards = {
        ("THR", DAY): day(departures=[
            flight("departures", "IRM1", "مشهد", "08:00", "08:05", board_registration="EP-MOH"),
            flight("departures", "IRM2", "مشهد", "09:00", "09:05"),
            flight("departures", "IRM3", "مشهد", "10:00", "10:05"),
        ]),
        ("MHD", DAY): day(arrivals=[flight("arrivals", "IRM1", "تهران", "09:30", "09:35")]),
    }  # fmt: skip
    read, asked = [], []

    def read_day(when, wanted, _):
        read.append(when)
        assert wanted == {"IRM1", "IRM2", "IRM3"}
        return ([leg("IRM2", "09:10", "10:00")], 5) if when == DAY else None

    def ask(number):
        asked.append(number)
        return [leg("IRM3", "10:06", "11:00", "flightradar24", origin="THR", landed=True)]

    arguments = {"boards_of": lambda days: boards, "read_day": read_day, "ask": ask}
    assert gather(tmp_path, today, **arguments)
    assert asked == ["IRM3"] and {item.callsign for item in load_legs(tmp_path, [DAY])} == {"IRM2", "IRM3"}
    read.clear()
    assert gather(tmp_path, today, **arguments)
    assert DAY not in read and asked == ["IRM3"]
    assert json.loads((tmp_path / "legs/sources").read_text()) == {"day": "2026-12-30"}


def test_a_refused_connection_is_tried_again(monkeypatch):
    answers = [urllib.error.URLError("refused"), urllib.error.URLError("refused"), io.BytesIO(b"text")]
    waits = []

    def urlopen(request, timeout):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(aircraft.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(aircraft.time, "sleep", waits.append)
    assert aircraft.fetch_raw("mhd-archive", "x") == "text" and waits == [0, 2, 4]
    answers[:] = [urllib.error.HTTPError("", 404, "", None, None)]
    assert aircraft.fetch_raw("mhd-archive", "x") is None
    answers[:] = [urllib.error.URLError("refused")] * 5
    with pytest.raises(AircraftError):
        aircraft.fetch_raw("mhd-archive", "x")
