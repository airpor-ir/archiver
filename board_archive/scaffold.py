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


def poll_cron(position: int) -> str:
    """GitHub's schedule for the readings of the archive at a position in the list, so that they take turns."""
    return f"{position % 10}-59/10 * * * *"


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
        "POLL_CRON": poll_cron(list(airports()).index(airport.iata)),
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
