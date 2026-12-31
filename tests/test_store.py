import json
from datetime import datetime, timedelta

from board_archive.build import aggregate, artifacts
from board_archive.flight import Row, make_record
from board_archive.store import TEHRAN, observe
from board_archive.verify import verify

START = datetime(2026, 12, 30, 10, 0, tzinfo=TEHRAN)
DAY = START.date()


def row(number="IRM1", scheduled="2026-12-30T12:00:00", place="تهران", id=None, **fields):
    return Row(id, make_record("arrivals", flight_number=number, scheduled=scheduled, airport={"en": None, "fa": place}, **fields))


def look(archive, minutes, *arrivals):
    return observe(archive, {"arrivals": list(arrivals), "departures": []}, START + timedelta(minutes=minutes))


def stored(archive, day=DAY):
    return archive.load_day(day)["arrivals"]


def test_a_flight_through_its_day(make_archive):
    archive = make_archive()
    assert look(archive, 0, row()).new == 1
    assert look(archive, 10, row()).changed == 0
    assert look(archive, 20, row(estimated="2026-12-30T12:30:00")).changed == 1
    look(archive, 30, row(estimated="2026-12-30T12:30:00"))
    assert not look(archive, 40).gone  # one empty reading is not trusted
    assert look(archive, 50).gone == 1
    flight = stored(archive)["IRM1"]
    assert flight["history"] == [
        {"at": "2026-12-30T10:20:00+03:30", "changes": {"estimated": [None, "2026-12-30T12:30:00"]}}
    ]
    assert flight["first_seen"] == "2026-12-30T10:00:00+03:30"
    assert flight["last_seen"] == "2026-12-30T10:30:00+03:30"
    assert flight["gone_at"] == "2026-12-30T10:40:00+03:30"
    assert verify(archive).errors == []


def test_same_number_twice_a_day(make_archive):
    archive = make_archive()
    morning, evening = row(), row(scheduled="2026-12-30T20:00:00")
    look(archive, 0, evening, morning)
    assert {key: flight["scheduled"][11:13] for key, flight in stored(archive).items()} == {"IRM1": "12", "IRM1-2": "20"}
    # The second flight stays itself when the first one is not listed any more.
    look(archive, 10, evening)
    assert stored(archive)["IRM1"]["gone_at"] and stored(archive)["IRM1-2"]["gone_at"] is None
    assert stored(archive)["IRM1-2"]["history"] == []


def test_a_moved_schedule_is_the_same_flight(make_archive):
    archive = make_archive()
    look(archive, 0, row())
    look(archive, 10, row(scheduled="2026-12-30T14:00:00"))
    assert list(stored(archive)) == ["IRM1"]
    assert stored(archive)["IRM1"]["history"][0]["changes"]["scheduled"][1] == "2026-12-30T14:00:00"
    # Another place, or a time far off, is another flight.
    look(archive, 20, row(scheduled="2026-12-30T14:00:00"), row(place="مشهد", scheduled="2026-12-30T15:00:00"))
    look(archive, 30, row(scheduled="2026-12-30T14:00:00"), row(scheduled="2026-12-30T23:00:00"))
    assert set(stored(archive)) == {"IRM1", "IRM1-2", "IRM1-3"}


def test_a_longer_number_is_another_flight(make_archive):
    archive = make_archive()
    look(archive, 0, row("IRM1"), row("IRM12"))
    look(archive, 10, row("IRM12"), row("IRM1"))
    assert set(stored(archive)) == {"IRM1", "IRM12"} and not stored(archive)["IRM1"]["history"]


def test_board_ids_are_kept(make_archive):
    archive = make_archive("KIH")
    look(archive, 0, row(id="193232"), row(id="193233"))
    assert set(stored(archive)) == {"193232", "193233"}


def test_a_flight_that_comes_back(make_archive):
    archive = make_archive()
    look(archive, 0, row(), row("IRM2"), row("IRM3"))
    look(archive, 10, row(), row("IRM2"))
    assert stored(archive)["IRM3"]["gone_at"]
    assert look(archive, 20, row(), row("IRM2"), row("IRM3")).returned == 1
    assert stored(archive)["IRM3"]["gone_at"] is None


def test_airport_without_flights(make_archive):
    archive = make_archive("SRY")
    look(archive, 0)
    look(archive, 10)
    assert archive.days() == [] and len(archive.load_readings(DAY)) == 2
    assert verify(archive).ok and aggregate(archive) == []
    names = {path.name for path in artifacts(archive, archive.root / "artifact")}
    assert names == {"flights.csv", "changes.csv", "aircraft.csv"}


def test_both_calendars_and_release_files(make_archive):
    archive = make_archive()
    look(archive, 0, row(board_registration="EP-MOH"))
    assert (archive.root / "jalali/1405/10/09").read_text() == (archive.root / "gregorian/2026/12/30").read_text()
    assert len(aggregate(archive)) == 2
    files = {path.name: path for path in artifacts(archive, archive.root / "artifact")}
    header, line = files["flights.csv"].read_text().splitlines()
    values = dict(zip(header.split(","), line.split(",")))
    assert values["id"] == "IRM1" and values["date_jalali"] == "1405-10-09" and values["airport_fa"] == "تهران"
    assert values["board_registration"] == "EP-MOH" and "registration" not in values
    assert list(json.loads(files["jalali_7days.min.json"].read_text())) == ["1405/10/09"]


def test_verify_notices_damage(make_archive):
    archive = make_archive()
    look(archive, 0, row())
    (archive.root / "jalali/1405/10/09").write_text("{}")
    assert not verify(archive).ok
