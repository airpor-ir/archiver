import json
from datetime import datetime
from pathlib import Path

import pytest

from board_archive.airports import airports
from board_archive.boards import READERS, fids, kish, qeshm
from board_archive.flight import FIELDS, near
from board_archive.http import LayoutError
from board_archive.names import CITIES, airline, city, city_code

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 30, 20, 45)  # a Wednesday


def read(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def flights(rows):
    return {row.record["flight_number"]: row.record for row in rows}


# --- the list of airports ------------------------------------------------------------------------


def test_every_airport_is_complete():
    assert len(airports()) == 38
    for airport in airports().values():
        assert airport.board in READERS and airport.repo == f"{airport.iata.lower()}-archive"
        assert len(airport.icao) == 4 and airport.icao.startswith("OI")
        assert (airport.board == "fids") == (airport.board_id is not None)
        # Flights to it must find its board from the other end.
        assert city_code(airport.city["fa"]) == airport.iata
    assert len({airport.icao for airport in airports().values()}) == 38
    assert len({airport.board_id for airport in airports().values() if airport.board_id}) == 36


# --- names ---------------------------------------------------------------------------------------


def test_names_ignore_spelling():
    assert city("كيش") == city("کیش") == "Kish"
    assert city("خرم\u200cآباد") == city("خرم آباد") == "Khorramabad"
    assert airline("سپهران ایر") == airline("سپهران") == "Sepehran Airlines"
    assert airline("ایران ایرتور", "IRA123") == "Iran Airtour"
    assert airline("", "AFG402") == "Ariana Afghan Airlines"
    assert airline("ناشناخته", "ZZZ1") is None and city("ناشناخته") is None


def test_a_city_code_has_one_name():
    by_code = {}
    for name, code in CITIES.values():
        assert by_code.setdefault(code, name) == name


# --- times ---------------------------------------------------------------------------------------


def test_near_picks_the_day():
    late = datetime(2026, 12, 30, 23, 50)
    assert near(late, datetime(1, 1, 1, 0, 20).time()) == "2026-12-31T00:20:00"
    assert near(late, datetime(1, 1, 1, 23, 40).time()) == "2026-12-30T23:40:00"
    early = datetime(2026, 12, 30, 0, 10)
    assert near(early, datetime(1, 1, 1, 23, 55).time()) == "2026-12-29T23:55:00"
    assert near(early, None) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("چهارشنبه 10:05", "2026-12-30 10:05"),
        ("پنجشنبه 01:15", "2026-12-31 01:15"),
        ("سه شنبه 23:50", "2026-12-29 23:50"),
        ("جمعه 00:00", "2027-01-01 00:00"),
        ("شنبه 08:00", "2027-01-02 08:00"),
        ("یکشنبه 08:00", "2026-12-27 08:00"),
        ("دوشنبه 08:00", "2026-12-28 08:00"),
    ],
)
def test_weekday_gives_the_date(text, expected):
    assert fids.scheduled_at(text, NOW) == datetime.fromisoformat(expected)


# --- fids.airport.ir -----------------------------------------------------------------------------


def test_fids_real_page():
    board = fids.parse(read("fids_tbz.html"), NOW)
    assert (len(board["arrivals"]), len(board["departures"])) == (18, 18)
    for direction, rows in board.items():
        for row in rows:
            assert row.id is None
            assert tuple(row.record) == FIELDS[direction]
            assert row.record["airport"]["en"] and row.record["airline"]["en"]
            assert row.record["dispatch_status"] or row.record["remark"]
            # The page itself dates tomorrow's flights, and today's international ones, 2027-01-01.
            assert row.record["scheduled"][:10] in ("2026-12-30", "2026-12-31")
    first = board["arrivals"][0].record
    assert first["flight_number"] == "TBZ5602"
    assert first["airline"] == {"en": "ATA Airlines", "fa": "آتا"}
    assert first["airport"] == {"en": "Tehran", "fa": "تهران"}
    assert first["scheduled"] == "2026-12-30T09:30:00" and first["actual"] == "2026-12-30T09:30:00"
    assert first["dispatch_status"] == {"en": "Arrived", "fa": "نشست"}
    assert first["remark"] == {"en": "Baggage Claim Closed", "fa": "پایان دریافت بار"}
    assert first["flight_type"] == "domestic" and first["board_aircraft"] == "MD83"
    assert {row.record["flight_type"] for row in board["departures"]} == {"domestic", "international"}


def test_fids_drops_template_variables():
    board = fids.parse(read("fids_lfm.html"), NOW)
    flight = board["arrivals"][0].record
    assert flight["flight_number"] == "VRH6807" and flight["scheduled"] == "2026-12-30T14:30:00"
    assert flight["airport"] == {"en": "Najaf", "fa": "نجف"}
    assert flight["board_registration"] is None


def test_fids_airport_without_flights():
    assert fids.parse(read("fids_snx.html"), NOW) == {"arrivals": [], "departures": []}


def test_fids_page_without_tables_is_an_error():
    with pytest.raises(LayoutError):
        fids.parse("<html><body>خطا</body></html>", NOW)
    with pytest.raises(LayoutError):
        fids.parse(read("fids_snx.html").replace("<table", "<div"), NOW)


SCHEDULED = datetime(2026, 12, 30, 12, 0)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("طبق برنامه", ("On Time", None, None, None)),
        ("تاخیردارد13:10 | پذیرش مسافر", ("Delayed", "Check-in Now", "13:10", None)),
        ("تاخیردارد", ("Delayed", None, None, None)),
        ("باطل شد 18:33", ("Cancelled", None, None, None)),
        ("پروازکرد12:04", ("Departed", None, None, "12:04")),
        ("تخمین نشست 12:40 | نشست12:39 | پایان دریافت بار", ("Arrived", "Baggage Claim Closed", "12:40", "12:39")),
        ("تخمین نشست 12:40", (None, "Estimated Landing", "12:40", None)),
        ("پایان پذیرش مسافر | در حال سوار شدن", (None, "Boarding", None, None)),
    ],
)
def test_fids_statuses(text, expected):
    values = fids.parse_status(text, SCHEDULED)
    english = [(values.get(name) or {}).get("en") for name in ("dispatch_status", "remark")]
    times = [value and value[11:16] for value in (values.get("estimated"), values.get("actual"))]
    assert (*english, *times) == expected
    assert values["board_status"] == {"en": None, "fa": text}


def test_fids_keeps_an_unknown_status():
    values = fids.parse_status("چیز تازه 12:30", SCHEDULED)
    assert values["remark"] == {"en": None, "fa": "چیز تازه"} and "dispatch_status" not in values


def test_registration():
    assert fids.registration("EPJIA") == "EP-JIA"
    assert fids.registration("TCJJK") == "TCJJK"
    assert fids.registration("") is None


# --- Kish ----------------------------------------------------------------------------------------


def test_kish_real_answer():
    board = kish.parse(read("kish.json"))
    source = json.loads(read("kish.json"))["data"]["en"]
    assert len(board["arrivals"]) == len(source["arrival"]) and len(board["departures"]) == len(source["departure"])
    records = [row.record for rows in board.values() for row in rows]
    assert all(row.id.isdigit() for rows in board.values() for row in rows)
    statuses = {record["dispatch_status"]["en"] for record in records}
    assert statuses <= {"On Time", "Delayed", "Cancelled", "Departed", "Arrived"} and "Cancelled" in statuses
    for record in records:
        done = record["dispatch_status"]["en"] in ("Departed", "Arrived")
        assert (record["actual"] is not None) == done
        assert record["airline"]["fa"] and record["airport"]["en"] and record["airport"]["fa"]
    delayed = flights(board["departures"])
    late = next(r for r in delayed.values() if r["estimated"] and r["actual"])
    assert late["check_in_text"] and late["dispatch_status"]["fa"] == "پرواز کرد"


def test_kish_broken_answer_is_an_error():
    for text in ("<html>", "{}", '{"data": {"en": {}, "fa": {}}}', '{"data": null}'):
        with pytest.raises(LayoutError):
            kish.parse(text)


# --- Qeshm ---------------------------------------------------------------------------------------


def test_qeshm_real_answer():
    rows = qeshm.parse("arrivals", read("qeshm_arrival.json"))
    assert len(rows) == 4 and all(row.id.isdigit() for row in rows)
    landed = rows[1].record
    assert landed["flight_number"] == "TBN6227" and landed["airline"] == {"en": "Taban Air", "fa": "تابان"}
    assert landed["scheduled"] == "2026-12-30T12:15:00" and landed["actual"] == "2026-12-30T13:41:00"
    assert landed["estimated"] is None and landed["dispatch_status"]["en"] == "Arrived"
    # A flight that is still to come has an "actual time" too, which is its scheduled one.
    coming = rows[-1].record
    assert coming["actual"] is None and coming["estimated"] is None and coming["dispatch_status"]["en"] == "On Time"
    assert len(qeshm.parse("departures", read("qeshm_departure.json"))) == 4


def test_qeshm_partial_answer_is_an_error():
    answer = json.loads(read("qeshm_arrival.json"))
    answer["Total"] = 90
    with pytest.raises(LayoutError):
        qeshm.parse("arrivals", json.dumps(answer))
