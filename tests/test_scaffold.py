import json
import re
from datetime import datetime

from board_archive.airports import CODE_ROOT, airport_of, airports
from board_archive.freshness import check
from board_archive.scaffold import scaffold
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


def test_only_the_readings_have_a_schedule_on_github(tmp_path):
    """The trigger starts everything. The readings also have GitHub's schedule, in case it stops."""
    airport = airports()["MHD"]
    scaffold(airport, tmp_path, CODE_ROOT)
    workflows = {path.name: path.read_text(encoding="utf-8") for path in (tmp_path / ".github/workflows").iterdir()}
    assert {name for name, text in workflows.items() if "schedule:" in text} == {"poll.yml"}
    assert 'cron: "1-59/10 * * * *"' in workflows["poll.yml"]
    assert all("workflow_dispatch:" in text for text in workflows.values())


def test_freshness():
    now = datetime(2026, 12, 31, 1, 0, tzinfo=TEHRAN)
    files = {
        "readings/gregorian/2026/12/30": [f"2026-12-30T{h}:{m}0:00+03:30" for h in (21, 22, 23) for m in range(6)],
        "readings/gregorian/2026/12/31": [f"2026-12-31T00:{m}0:00+03:30" for m in range(6)],
    }

    def fetch(repo, path):
        return None if repo == "syz-archive" else "".join(json.dumps({"at": at}) + "\n" for at in files[path])

    assert check([airports()["MHD"], airports()["SYZ"]], now, fetch) == ["SYZ"]
