"""The airports that have an archive, from ``airports.json``.

Every archive repository names its airport in ``airport.json`` (``{"iata": "THR"}``); everything else about
the airport is here, so that a correction does not need a commit in the archive.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

OWNER = "airpor-ir"
CODE_ROOT = Path(__file__).resolve().parent.parent
CONFIG = "airport.json"

PAGES = {
    "fids": "https://fids.airport.ir/{board_id}/",
    "kish": "https://kishairport.ir/flight-information",
    "qeshm": "https://padmco.com/arrivals/",
}


@dataclass(frozen=True)
class Airport:
    iata: str
    icao: str
    name: dict[str, str]
    city: dict[str, str]
    repo: str
    board: str  # the module in boards/ that reads it
    board_id: str | None  # the airport's number on fids.airport.ir

    @property
    def page(self) -> str:
        """The board as people see it."""
        return PAGES[self.board].format(board_id=self.board_id)

    @property
    def repository(self) -> str:
        return f"https://github.com/{OWNER}/{self.repo}"

    @property
    def site(self) -> str:
        """Where the RSS feeds are."""
        return f"https://{OWNER}.github.io/{self.repo}"


@cache
def airports() -> dict[str, Airport]:
    rows = json.loads((CODE_ROOT / "airports.json").read_text(encoding="utf-8"))
    return {row["iata"]: Airport(**row) for row in rows}


def airport_of(root: Path) -> Airport:
    """The airport an archive directory belongs to."""
    return airports()[json.loads((root / CONFIG).read_text(encoding="utf-8"))["iata"]]
