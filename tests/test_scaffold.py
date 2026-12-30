import json
import re
from datetime import datetime

from board_archive.airports import CODE_ROOT, airport_of, airports
from board_archive.freshness import check
from board_archive.scaffold import crons, scaffold
from board_archive.store import TEHRAN


def test_every_archive(tmp_path):
    for airport in airports().values():
        root = tmp_path / airport.repo
        changed = scaffold(airport, root, CODE_ROOT)
        assert {"README.md", "LICENSE", "airport.json", ".github/workflows/poll.yml", ".zenodo.json"} <= set(changed)
        assert scaffold(airport, root, CODE_ROOT) == []
        assert airport_of(root) == airport
        for name in changed:
            text = (root / name).read_text(encoding="utf-8")
            assert not re.search(r"\{\{[A-Z_0-9]+\}\}", text), name
            assert "—" not in text and "–" not in text, name
        assert airport.name["en"] in (root / "README.md").read_text(encoding="utf-8")
        assert json.loads((root / ".zenodo.json").read_text(encoding="utf-8"))["title"].startswith(airport.iata)


def test_crons_are_valid_and_spread():
    limits = (59, 23, 31, 12, 7)
    seen = []
    for position in range(len(airports())):
        schedules = crons(position)
        seen.append(schedules["DAILY_CRON"])
        for cron in schedules.values():
            parts = cron.split()
            assert len(parts) == 5
            for part, limit in zip(parts, limits):
                assert all(int(number) <= limit for number in re.findall(r"\d+", part)), cron
    assert len(set(seen)) == len(airports())


def test_freshness():
    now = datetime(2026, 12, 31, 1, 0, tzinfo=TEHRAN)
    files = {
        "readings/gregorian/2026/12/30": [f"2026-12-30T{h}:{m}0:00+03:30" for h in (21, 22, 23) for m in range(6)],
        "readings/gregorian/2026/12/31": [f"2026-12-31T00:{m}0:00+03:30" for m in range(6)],
    }

    def fetch(repo, path):
        return None if repo == "syz-archive" else "".join(json.dumps({"at": at}) + "\n" for at in files[path])

    assert check([airports()["MHD"], airports()["SYZ"]], now, fetch) == ["SYZ"]
