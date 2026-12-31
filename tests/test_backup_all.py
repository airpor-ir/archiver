import json
import subprocess
import zipfile
from datetime import datetime

import pytest

from board_archive import backup, backup_all
from board_archive.airports import airports
from board_archive.store import TEHRAN

NOW = datetime(2026, 12, 31, 3, tzinfo=TEHRAN)


@pytest.fixture
def snapshot(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    for name in ("archives.zip", "README.md", "flights.csv"):
        (out / name).write_text(name)
    return backup_all.describe(out, NOW, {"thr-archive": "abc"})


def test_every_archive_is_in_the_zip_with_its_history(tmp_path, monkeypatch):
    origin = tmp_path / "origin"
    subprocess.run(["git", "init", "-q", "-b", "main", str(origin)], check=True)
    for text in ("first", "second"):
        (origin / "file").write_text(text)
        subprocess.run(["git", "-C", str(origin), "add", "."], check=True)
        command = ["git", "-C", str(origin), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", text]
        subprocess.run(command, check=True)
    two = dict(list(airports().items())[:2])
    monkeypatch.setattr(backup_all, "airports", lambda: two)

    commits = backup_all.write_bundles(tmp_path, source=lambda airport: str(origin))

    assert list(commits) == [airport.repo for airport in two.values()]
    zipfile.ZipFile(tmp_path / "archives.zip").extract("thr-archive.bundle", tmp_path)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(tmp_path / "thr-archive.bundle"), str(clone)], check=True)
    log = subprocess.run(["git", "-C", str(clone), "log", "--format=%s"], capture_output=True, text=True).stdout
    assert log.split() == ["second", "first"] and (clone / "file").read_text() == "second"

    monkeypatch.setattr(backup_all, "airports", lambda: two)
    with pytest.raises(backup.BackupError, match="thr-archive"):
        backup_all.write_bundles(tmp_path, source=lambda airport: str(tmp_path / "nowhere"))


def test_one_item_file_after_file(snapshot, monkeypatch):
    sent, pauses = [], []
    monkeypatch.setattr(backup, "request", lambda method, url, **options: sent.append((method, url, options)))
    monkeypatch.setattr(backup_all.time, "sleep", pauses.append)

    assert backup_all.upload(snapshot, "a", "s", pause=30) == "iran-flight-boards-20261231"

    base = "https://s3.us.archive.org/iran-flight-boards-20261231/"
    names = ["archives.zip", "README.md", "flights.csv", "SHA256SUMS", "snapshot.json"]
    assert [(method, url) for method, url, _ in sent] == [("PUT", base + name) for name in names]
    assert pauses == [30] * 4
    assert not any(options.get("retries") for *_, options in sent)
    headers = sent[0][2]["headers"]
    assert headers["x-archive-meta-mediatype"] == "data" and headers["x-archive-meta01-subject"] == "flights"
    assert all(value.isascii() for value in headers.values())
    assert json.loads((snapshot.directory / "snapshot.json").read_text())["commits"] == {"thr-archive": "abc"}


def test_a_refusal_ends_the_upload(snapshot, monkeypatch):
    asked = []

    def refuse(method, url, **options):
        asked.append(url)
        raise backup.BackupError("HTTP 503: SlowDown")

    monkeypatch.setattr(backup, "request", refuse)
    with pytest.raises(backup.BackupError, match="SlowDown"):
        backup_all.upload(snapshot, "a", "s", pause=0)
    assert len(asked) == 1
