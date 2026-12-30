"""Writes the files of an archive repository that are not data, from ``templates/``.

Everything except the README's facts about its board is the same in every archive, so a change to a template
is applied to all of them with ``python -m board_archive scaffold <directory>``. Data files are never touched.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .airports import CONFIG, Airport, airports
from .store import write_text

COPYRIGHT = "LICENSE"


def _cron(minutes: int, days: str) -> str:
    return f"{minutes % 60} {minutes // 60} {days}"


def crons(position: int) -> dict[str, str]:
    """The schedules of the archive at a position in the list, spread out so that they do not all start at once."""
    return {
        "POLL_CRON": f"{position % 10}-59/10 * * * *",
        "DAILY_CRON": _cron(20 * 60 + 40 + position, "* * *"),  # 00:10 to 00:47 in Tehran
        "AIRCRAFT_CRON_1": _cron(7 * 60 + 2 * position, "* * *"),  # after gather.yml
        "AIRCRAFT_CRON_2": _cron(13 * 60 + 2 * position, "* * *"),
        "WEEKLY_CRON": _cron(5 * position, "* * 1"),
        "MONTHLY_CRON": _cron(4 * 60 + 5 * position, "2 * *"),
    }


def scaffold(airport: Airport, out: Path, code: Path) -> list[str]:
    """Write the files of one archive. Returns those that changed."""
    templates = code / "templates"
    values = {
        "IATA": airport.iata,
        "ICAO": airport.icao,
        "NAME": airport.name["en"],
        "NAME_FA": airport.name["fa"],
        "CITY": airport.city["en"],
        "REPO": airport.repo,
        "PAGE": airport.page,
        "SITE": airport.site,
        "BOARD": (templates / "boards" / f"{airport.board}.md").read_text(encoding="utf-8").strip(),
        "ITEM_PREFIX": f"{airport.iata.lower()}-flight-board-archive",
        **crons(list(airports()).index(airport.iata)),
    }

    def filled(text: str) -> str:
        # The board's text has placeholders of its own, so it goes in first.
        for name in ("BOARD", *values):
            text = text.replace("{{" + name + "}}", values[name])
        return text

    files = {
        path.relative_to(templates).as_posix(): filled(path.read_text(encoding="utf-8"))
        for path in templates.rglob("*")
        if path.is_file() and path.parent.name != "boards"
    }
    files[CONFIG] = json.dumps({"iata": airport.iata}) + "\n"
    changed = [name for name, text in sorted(files.items()) if write_text(out / name, text)]
    if not (out / COPYRIGHT).is_file():
        shutil.copy(code / COPYRIGHT, out / COPYRIGHT)
        changed.append(COPYRIGHT)
    return changed
