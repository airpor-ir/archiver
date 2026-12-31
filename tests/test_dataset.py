import csv
import json
from datetime import date, datetime
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from board_archive import dataset
from board_archive.build import AIRCRAFT_COLUMNS, CHANGE_COLUMNS, FLIGHT_COLUMNS
from board_archive.dataset import DatasetError, build

THR, IKA = "airpor-ir/thr-archive", "erfnzdeh/ika-archive"
PREVIOUS = "airpor-ir/archiver"


def table(columns, *rows):
    return "\n".join([",".join(columns), *(",".join(row.get(name, "") for name in columns) for row in rows)]) + "\n"


FLIGHT = {
    "direction": "departures", "id": "1", "date": "2026-12-30", "flight_number": "IRM1",
    "scheduled": "2026-12-30T12:00:00", "first_seen": "2026-12-30T10:00:00+03:30", "changes": "2", "airline_fa": "ماهان",
}  # fmt: skip
CHANGE = {"direction": "departures", "id": "1", "date": "2026-12-30", "field": "estimated", "to": "2026-12-30T12:30:00"}
PLANE = {"direction": "departures", "id": "1", "date": "2026-12-30", "registration": "EP-MOH", "sources": "board THR"}


def releases(**changed):
    files = {
        (THR, "flights.csv"): table(FLIGHT_COLUMNS, FLIGHT),
        (THR, "changes.csv"): table(CHANGE_COLUMNS, CHANGE),
        (THR, "aircraft.csv"): table(AIRCRAFT_COLUMNS, PLANE),
        # The same id on another board is another flight. IKA has columns of its own.
        (IKA, "flights.csv"): table([*FLIGHT_COLUMNS, "terminal_en"], {**FLIGHT, "terminal_en": "Salam", "estimated": "12:10"}),
        (IKA, "changes.csv"): table(CHANGE_COLUMNS),
        (IKA, "aircraft.csv"): table(AIRCRAFT_COLUMNS),
    }
    for name, text in changed.items():
        files[THR, f"{name}.csv"] = text

    def get(url):
        owner, repo, *_, name = url.removeprefix("https://github.com/").split("/")
        return files.get((f"{owner}/{repo}", name))

    get.files = files
    return get


def test_the_columns_of_every_archive_are_known():
    assert set(FLIGHT_COLUMNS) < set(dataset.FLIGHTS)
    assert ["board", *CHANGE_COLUMNS] == dataset.CHANGES and ["board", *AIRCRAFT_COLUMNS] == dataset.AIRCRAFT


def test_archives_become_one_dataset(tmp_path):
    rows = build(tmp_path, get=releases(), dataset_id="name/flights")
    assert len(rows) == 39 and {row["iata"]: row["flights"] for row in rows if row["flights"] != "0"} == {"IKA": "1", "THR": "1"}

    flights = list(csv.DictReader((tmp_path / "files/flights.csv").open(encoding="utf-8")))
    assert [(row["board"], row["terminal_en"]) for row in flights] == [("IKA", "Salam"), ("THR", "")]
    typed = pq.read_table(tmp_path / "files/flights.parquet").to_pylist()
    assert typed[1]["scheduled"] == datetime(2026, 12, 30, 12) and typed[1]["date"] == date(2026, 12, 30)
    assert typed[1]["first_seen"].isoformat() == "2026-12-30T10:00:00+03:30"
    assert typed[1]["changes"] == 2 and typed[1]["airline_fa"] == "ماهان" and typed[1]["gate"] is None
    # A time without its day stays in the CSV only.
    assert flights[0]["estimated"] == "12:10" and typed[0]["estimated"] is None

    assert {path.name for path in (tmp_path / "huggingface").iterdir()} == {
        "README.md", "flights.parquet", "changes.parquet", "aircraft.parquet", "airports.parquet"
    }  # fmt: skip
    metadata = json.loads((tmp_path / "kaggle/dataset-metadata.json").read_text(encoding="utf-8"))
    assert metadata["id"] == "name/flights" and metadata["description"].startswith("# Iran Airport")
    assert "<div" not in metadata["description"] and "\n# تابلوی پرواز" in metadata["description"]
    for resource in metadata["resources"]:
        header = (tmp_path / "kaggle" / resource["path"]).read_text(encoding="utf-8").splitlines()[0]
        fields = resource["schema"]["fields"]
        assert [field["name"] for field in fields] == header.split(",")
        assert all(field["description"] for field in fields), resource["path"]
    assert 6 <= len(metadata["title"]) <= 50 and 20 <= len(metadata["subtitle"]) <= 80  # Kaggle's limits


def test_a_dataset_that_would_be_wrong_is_not_built(tmp_path):
    with pytest.raises(DatasetError, match="does not know.*surprise"):
        build(tmp_path, get=releases(flights=table([*FLIGHT_COLUMNS, "surprise"], FLIGHT)))
    with pytest.raises(DatasetError, match="same board"):
        build(tmp_path, get=releases(flights=table(FLIGHT_COLUMNS, FLIGHT, FLIGHT)))
    with pytest.raises(DatasetError, match="changes has 1 flights"):
        build(tmp_path, get=releases(changes=table(CHANGE_COLUMNS, {**CHANGE, "id": "9"})))


def test_an_airport_does_not_disappear_unnoticed(tmp_path):
    get = releases()
    get.files[PREVIOUS, "airports.csv"] = "iata,flights\nTHR,100\nMHD,50\nSRY,0\n"
    with pytest.raises(DatasetError, match="no flights any more of MHD$"):
        build(tmp_path, get=get)


def test_a_release_from_before_aircraft_csv(tmp_path, capsys):
    get = releases(flights=table([*FLIGHT_COLUMNS, "registration", "aircraft_type", "icao24"], FLIGHT))
    del get.files[THR, "aircraft.csv"]
    build(tmp_path, get=get)
    assert "THR has flights but no aircraft.csv" in capsys.readouterr().out
    header = (tmp_path / "files/flights.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header.split(",") == dataset.FLIGHTS


def test_the_card_describes_every_column_and_has_no_blanks(tmp_path):
    build(tmp_path, get=releases())
    text = (tmp_path / "huggingface/README.md").read_text(encoding="utf-8")
    assert "{{" not in text and "2 flights at 2 airports" in text
    assert "\u2014" not in text and "عرفانزاده" in text
    for column in (*dataset.FLIGHTS, *dataset.AIRCRAFT):
        assert f"`{column}`" in text, column


def test_kaggle_gets_a_cover_and_a_notebook(tmp_path):
    build(tmp_path, get=releases(), dataset_id="name/flights")
    cover = (tmp_path / "kaggle/dataset-cover-image.png").read_bytes()
    width, height = (int.from_bytes(cover[start : start + 4], "big") for start in (16, 20))
    assert width == 2 * height >= 560  # Kaggle's header, uncropped
    metadata = json.loads((tmp_path / "notebook/kernel-metadata.json").read_text(encoding="utf-8"))
    assert metadata["dataset_sources"] == ["name/flights"] and metadata["is_private"] == "false"
    assert metadata["id"] == "name/" + metadata["title"].lower().replace(" ", "-")
    assert (tmp_path / "notebook" / metadata["code_file"]).is_file()


def test_kaggle_gets_whole_paragraphs():
    text = "# A\ntext\n\none\ntwo\n\n- item\n  goes on\n- next\n\n| a |\n|---|\n| b |\n\n```python\nx = 1\ny = 2\n```\n`c` and\nd\n"
    assert dataset.unwrapped(text) == (
        "# A\ntext\n\none two\n\n- item goes on\n- next\n\n| a |\n|---|\n| b |\n\n```python\nx = 1\ny = 2\n```\n`c` and d"
    )


def test_the_card_of_the_repository_exists():
    assert dataset.CARD == Path(dataset.__file__).parent.parent / "dataset" / "README.md" and dataset.CARD.is_file()
