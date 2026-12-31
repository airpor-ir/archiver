"""One dataset of every airport, from the release files of all the archives, IKA's included.

Every row says whose board it is from (``board``, an IATA code), and the columns are the union of what the boards
have. The files of an archive stay as they are; this only puts them together:

- ``files/``: ``flights``, ``changes``, ``aircraft`` and ``airports``, each as CSV and as Parquet, for the release;
- ``huggingface/``: the Parquet files with the dataset card (``dataset/README.md``);
- ``kaggle/``: the CSV files with ``dataset-metadata.json``, which has the same card as its description, and the cover;
- ``notebook/``: ``dataset/example.ipynb`` as a Kaggle notebook that reads the dataset there.

The CSV files hold the text of the archives. In the Parquet files dates and times have types.
"""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import certifi

from .airports import CODE_ROOT, airports
from .http import user_agent

HOME = "https://github.com/airpor-ir/archiver"
CARD = CODE_ROOT / "dataset" / "README.md"
COVER = CODE_ROOT / "dataset" / "cover.png"  # 2:1, for Kaggle
NOTEBOOK = CODE_ROOT / "dataset" / "example.ipynb"

SOURCES = """\
The public flight boards of the airports, read every 10 minutes: [ikac.ir](https://www.ikac.ir/) for Imam Khomeini \
Airport, [kishairport.ir](https://kishairport.ir/flight-information) for Kish, [padmco.com](https://padmco.com/arrivals/) \
for Qeshm, and [fids.airport.ir](https://fids.airport.ir/) of the Iran Airports Company for the others. `airports.csv` has \
the address of each board. The aircraft come from Mehrabad's board, [adsb.lol](https://www.adsb.lol/), \
[AirLabs](https://airlabs.co/), [Flightradar24](https://www.flightradar24.com/) and \
[Flightera](https://www.flightera.net/); the `sources` column says which. The code that reads them is at \
[github.com/airpor-ir/archiver](https://github.com/airpor-ir/archiver)."""

FLIGHTS = [
    "board", "direction", "id", "date", "date_jalali", "flight_number", "iata_code",
    "airline_en", "airline_fa", "airport_en", "airport_fa", "airport_two_en", "airport_two_fa",
    "terminal_en", "terminal_fa", "flight_type", "scheduled", "estimated", "actual",
    "dispatch_status_en", "dispatch_status_fa", "remark_en", "remark_fa", "board_status_en", "board_status_fa",
    "flight_status", "type", "gate", "belt", "check_in_text", "check_in_start", "check_in_end", "gate_end",
    "chute_text", "id_control", "board_registration", "board_aircraft",
    "first_seen", "last_seen", "gone_at", "changes",
]  # fmt: skip
CHANGES = ["board", "direction", "id", "date", "flight_number", "at", "field", "from", "to"]
AIRCRAFT = [
    "board", "direction", "id", "date", "flight_number",
    "registration", "aircraft_type", "icao24", "tracked_from", "tracked_to", "sources",
]  # fmt: skip
AIRPORTS = [
    "iata", "icao", "name_en", "name_fa", "city_en", "city_fa", "board_url", "archive_url",
    "first_date", "last_date", "flights",
]  # fmt: skip
TABLES = {"flights": FLIGHTS, "changes": CHANGES, "aircraft": AIRCRAFT}

# Until 2026-12-31 flights.csv had these. They are in aircraft.csv now.
MOVED = {"registration", "aircraft_type", "icao24"}

DATES = {"date", "first_date", "last_date"}
LOCAL_TIMES = {"scheduled", "estimated", "actual", "check_in_start", "check_in_end", "gate_end"}
MOMENTS = {"first_seen", "last_seen", "gone_at", "at", "tracked_from", "tracked_to"}
COUNTS = {"changes", "flights"}

Row = dict[str, str]
Fetch = Callable[[str], str | None]


class DatasetError(Exception):
    """The dataset would be wrong or incomplete, so it is not built."""


@dataclass(frozen=True)
class Board:
    iata: str
    icao: str
    name: dict[str, str]
    city: dict[str, str]
    page: str
    repository: str

    def release_file(self, name: str) -> str:
        return f"{self.repository}/releases/latest/download/{name}"


IKA = Board(
    "IKA",
    "OIIE",
    {"en": "Imam Khomeini International Airport", "fa": "فرودگاه امام خمینی"},
    {"en": "Tehran", "fa": "تهران"},
    "https://www.ikac.ir/",
    "https://github.com/erfnzdeh/ika-archive",
)


def boards() -> list[Board]:
    return [IKA] + [Board(a.iata, a.icao, a.name, a.city, a.page, a.repository) for a in airports().values()]


def fetch(url: str, *, timeout: float = 120.0) -> str | None:
    """A release file, or ``None`` if there is none."""
    context = ssl.create_default_context(cafile=certifi.where())
    failure: Exception | None = None
    for attempt in range(5):
        time.sleep(2**attempt if attempt else 0)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": user_agent()})
            with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
                return response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            failure = error
        except OSError as error:
            failure = error
    raise DatasetError(f"{url}: {failure}")


# --- putting the archives together ---------------------------------------------------------------


def read_board(board: Board, get: Fetch) -> dict[str, list[Row]]:
    """The rows of one archive. An archive without a release has had no flights yet."""
    tables: dict[str, list[Row]] = {name: [] for name in TABLES}
    for name, columns in TABLES.items():
        text = get(board.release_file(f"{name}.csv"))
        if text is None:
            if name == "flights":
                return tables
            print(f"::warning::{board.iata} has flights but no {name}.csv", flush=True)
            continue
        reader = csv.DictReader(io.StringIO(text))
        unknown = set(reader.fieldnames or ()) - set(columns) - (MOVED if name == "flights" else set())
        if unknown:
            raise DatasetError(f"{board.iata} {name}.csv has columns the dataset does not know: {sorted(unknown)}")
        for row in reader:
            tables[name].append({"board": board.iata, **{key: row[key] for key in columns if key in row}})
    return tables


def check(tables: dict[str, list[Row]]) -> None:
    key = ("board", "date", "direction", "id")
    keys = {name: [tuple(row[column] for column in key) for row in tables[name]] for name in TABLES}
    known = set(keys["flights"])
    if len(known) != len(keys["flights"]):
        raise DatasetError("two flights have the same board, date, direction and id")
    for name in ("changes", "aircraft"):
        if strays := set(keys[name]) - known:
            raise DatasetError(f"{name} has {len(strays)} flights that flights does not have, such as {min(strays)}")


def airport_rows(all_boards: Iterable[Board], flights: list[Row]) -> list[Row]:
    days: dict[str, list[str]] = {}
    for row in flights:
        days.setdefault(row["board"], []).append(row["date"])
    rows = []
    for board in all_boards:
        seen = days.get(board.iata, [])
        rows.append(
            {
                "iata": board.iata, "icao": board.icao,
                "name_en": board.name["en"], "name_fa": board.name["fa"],
                "city_en": board.city["en"], "city_fa": board.city["fa"],
                "board_url": board.page, "archive_url": board.repository,
                "first_date": min(seen, default=""), "last_date": max(seen, default=""), "flights": str(len(seen)),
            }
        )  # fmt: skip
    return rows


def refuse_lost_boards(previous: str | None, rows: list[Row]) -> None:
    """An airport that had flights in the last dataset must have some now; else a release was not found."""
    now = {row["iata"] for row in rows if row["flights"] != "0"}
    before = {row["iata"] for row in csv.DictReader(io.StringIO(previous or "")) if row["flights"] != "0"}
    if lost := before - now:
        raise DatasetError(f"no flights any more of {', '.join(sorted(lost))}")


# --- writing -------------------------------------------------------------------------------------


def typed(column: str, text: str | None) -> Any:
    """The value of a Parquet column. A time the board gave only in part has none."""
    if not text:
        return None
    try:
        if column in DATES:
            return date.fromisoformat(text)
        if column in LOCAL_TIMES or column in MOMENTS:
            return datetime.fromisoformat(text) if len(text) >= len("2026-12-30T10:00:00") else None
        return int(text) if column in COUNTS else text
    except ValueError:
        return None


def write_table(directory: Path, name: str, columns: list[str], rows: list[Row]) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    with (directory / f"{name}.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns, restval="", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    def kind(column: str) -> Any:
        if column in DATES:
            return pa.date32()
        if column in LOCAL_TIMES:
            return pa.timestamp("s")
        if column in MOMENTS:
            return pa.timestamp("s", tz="Asia/Tehran")
        return pa.int32() if column in COUNTS else pa.string()

    arrays = {}
    for column in columns:
        values = [typed(column, row.get(column)) for row in rows]
        dropped = sum(1 for row, value in zip(rows, values) if row.get(column) and value is None)
        if dropped:
            print(f"::warning::{name}.{column}: {dropped} values are only in the CSV, since they do not parse", flush=True)
        arrays[column] = pa.array(values, kind(column))
    pq.write_table(pa.table(arrays), directory / f"{name}.parquet", compression="zstd")


def card(rows: list[Row], text: str) -> str:
    """The dataset card with today's numbers."""
    active = [row for row in rows if row["flights"] != "0"]
    values = {
        "FLIGHTS": f"{sum(int(row['flights']) for row in active):,}",
        "AIRPORTS": str(len(rows)),
        "ACTIVE": str(len(active)),
        "FIRST": min((row["first_date"] for row in active), default=""),
        "LAST": max((row["last_date"] for row in active), default=""),
    }
    for name, value in values.items():
        text = text.replace("{{" + name + "}}", value)
    return text


def unwrapped(text: str) -> str:
    """Markdown with every paragraph and list item on one line, since Kaggle shows a line break as one."""
    lines: list[str] = []
    code = False
    for line in text.splitlines():
        fence = line.startswith("```")
        starts_block = fence or re.match(r"\s*([-*>|#<]|\d+\. )", line)
        # Text goes on from a paragraph or a list item, but not from a table, a heading, a tag or code.
        follows = lines and lines[-1].strip() and not re.match(r"[|#<]|```|---", lines[-1])
        if not code and line.strip() and not starts_block and follows:
            lines[-1] += " " + line.strip()
        else:
            lines.append(line)
        code ^= fence
    return "\n".join(lines)


def column_descriptions(text: str, table: str) -> dict[str, str]:
    """What the card says about each column, from the table under the heading of that name."""
    section = re.search(rf"^### `{table}`\n(.*?)(?=^##)", text, flags=re.S | re.M)
    rows = re.findall(r"^\| (`.+?`) \| (.+) \|$", section[1] if section else "", flags=re.M)
    return {name: meaning.replace("`", "") for names, meaning in rows for name in re.findall(r"`(\w+)`", names)}


def file_descriptions(text: str) -> dict[str, str]:
    rows = re.findall(r"^\| `(\w+)` \| (.+) \|$", text.split("## Files", 1)[-1].split("###", 1)[0], flags=re.M)
    return {name: re.sub(r"\*\*|`|\[(.+?)\]\(.*?\)", r"\1", meaning) for name, meaning in rows}


def kaggle_type(column: str) -> str:
    if column in LOCAL_TIMES or column in MOMENTS or column in DATES:
        return "datetime"
    return "integer" if column in COUNTS else "string"


def kaggle_metadata(text: str, dataset_id: str) -> dict[str, Any]:
    files = file_descriptions(text)
    resources = []
    for name, columns in {**TABLES, "airports": AIRPORTS}.items():
        meanings = column_descriptions(text, name)
        fields = [{"name": key, "description": meanings.get(key, ""), "type": kaggle_type(key)} for key in columns]
        resources.append({"path": f"{name}.csv", "description": f"One row is {files[name]}", "schema": {"fields": fields}})
    body = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    # Kaggle shows Markdown inside a tag as it is written, so the Persian part goes without its direction.
    description = unwrapped(re.sub(r"^</?div.*>\n+", "", body, flags=re.M).strip())
    return {
        "title": "Iran Airport Flight Boards",
        "subtitle": "Flights, delays and every change on the boards of 39 airports, read every 10 min",
        "id": dataset_id,
        "licenses": [{"name": "other"}],  # more than one; the description says which
        "keywords": ["aviation", "tabular", "time series analysis"],
        "description": description,
        "resources": resources,
        "expectedUpdateFrequency": "weekly",
        "userSpecifiedSources": SOURCES,
    }


def notebook_metadata(dataset_id: str) -> dict[str, Any]:
    owner = dataset_id.split("/")[0]
    return {
        "id": f"{owner}/iran-airport-flight-boards-first-look",  # Kaggle makes it from the title
        "title": "Iran Airport Flight Boards First Look",
        "code_file": NOTEBOOK.name,
        "language": "python",
        "kernel_type": "notebook",
        "is_private": "false",
        "enable_gpu": "false",
        "enable_internet": "false",
        "dataset_sources": [dataset_id],
    }


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build(out: Path, *, get: Fetch = fetch, dataset_id: str = "") -> list[Row]:
    """Write the dataset into ``out``. Returns the rows of ``airports``."""
    everything = boards()
    with ThreadPoolExecutor(8) as pool:
        parts = list(pool.map(lambda board: read_board(board, get), everything))
    tables = {name: [row for part in parts for row in part[name]] for name in TABLES}
    if not tables["flights"]:
        raise DatasetError("no archive has flights")
    check(tables)
    rows = airport_rows(everything, tables["flights"])
    refuse_lost_boards(get(f"{HOME}/releases/latest/download/airports.csv"), rows)

    folders = {name: out / name for name in ("files", "huggingface", "kaggle", "notebook")}
    for folder in folders.values():
        folder.mkdir(parents=True, exist_ok=True)
    for name, columns in {**TABLES, "airports": AIRPORTS}.items():
        write_table(folders["files"], name, columns, rows if name == "airports" else tables[name])
        shutil.copy(folders["files"] / f"{name}.parquet", folders["huggingface"])
        shutil.copy(folders["files"] / f"{name}.csv", folders["kaggle"])
    text = card(rows, CARD.read_text(encoding="utf-8"))
    (folders["huggingface"] / "README.md").write_text(text, encoding="utf-8")
    write_json(folders["kaggle"] / "dataset-metadata.json", kaggle_metadata(text, dataset_id))
    shutil.copy(COVER, folders["kaggle"] / "dataset-cover-image.png")  # the name Kaggle looks for
    shutil.copy(NOTEBOOK, folders["notebook"])
    write_json(folders["notebook"] / "kernel-metadata.json", notebook_metadata(dataset_id))
    return rows
