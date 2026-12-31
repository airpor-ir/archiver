"""One weekly copy of all archives on the Internet Archive, as a single item.

Each archive used to upload an item of its own. That made 38 new items in a few minutes, which archive.org's spam
filter refused on 2026-12-31. Now there is one item a week, ``iran-flight-boards-{YYYYMMDD}``, with about a dozen
files that are sent one after the other with a pause between them. Nothing is sent again after a refusal: the
upload stops at the first one, and the next try is a week later or by hand.

The item holds ``archives.zip`` (a git bundle of every archive, with its full history), the files of the dataset of
all airports, its card as ``README.md``, ``SHA256SUMS`` and ``snapshot.json``. IKA's archive has backups of its own.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
import urllib.parse
import zipfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from . import backup, dataset
from .airports import Airport, airports
from .backup import CHECKSUMS, DATA_LICENSE_URL, IA_COLLECTION, IA_S3_URL, MANIFEST, BackupError, Snapshot

BUNDLES = "archives.zip"
PREFIX = "iran-flight-boards"
PAUSE = 30.0  # seconds between two files


def write_bundles(out: Path, source: Callable[[Airport], str] = lambda airport: airport.repository) -> dict[str, str]:
    """Put a git bundle of every archive into one zip. Returns the commit of each."""
    commits = {}
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(out / BUNDLES, "w") as bundles:
        for airport in airports().values():
            clone, bundle = Path(folder) / airport.repo, Path(folder) / f"{airport.repo}.bundle"
            try:
                # Only main: the data branch is made from it.
                command = ["git", "clone", "-q", "--bare", "--single-branch", "--branch", "main", source(airport), str(clone)]
                subprocess.run(command, check=True, capture_output=True, text=True, timeout=600)
                backup._git(clone, "bundle", "create", str(bundle), "HEAD", "main")
            except subprocess.SubprocessError as error:
                raise BackupError(f"{airport.repo}: {getattr(error, 'stderr', None) or error}") from None
            commits[airport.repo] = backup._git(clone, "rev-parse", "HEAD").strip()
            bundles.write(bundle, bundle.name)  # a bundle is compressed already
            bundle.unlink()
    return commits


def make_snapshot(out: Path, now: datetime, build: Callable[[Path], object] = dataset.build) -> Snapshot:
    """Write the files to send into ``out``, which must be new."""
    out.mkdir(parents=True)
    commits = write_bundles(out)
    with tempfile.TemporaryDirectory() as folder:
        build(Path(folder))
        for path in [*sorted(Path(folder, "files").iterdir()), Path(folder, "huggingface", "README.md")]:
            (out / path.name).write_bytes(path.read_bytes())
    return describe(out, now, commits)


def describe(out: Path, now: datetime, commits: dict[str, str]) -> Snapshot:
    names = [BUNDLES, *sorted(path.name for path in out.iterdir() if path.name != BUNDLES)]
    sums = {name: backup._sha256(out / name) for name in names}
    (out / CHECKSUMS).write_text("".join(f"{sums[name]}  {name}\n" for name in names), encoding="utf-8")
    day = now.date().isoformat()
    files = {name: {"size": (out / name).stat().st_size, "sha256": sums[name]} for name in names}
    manifest = json.dumps({"date": day, "commits": commits, "files": files}, indent=2)
    (out / MANIFEST).write_text(manifest + "\n", encoding="utf-8")
    return Snapshot(out, day, "", [*names, CHECKSUMS, MANIFEST])


def metadata(date: str) -> list[tuple[str, str]]:
    return [
        ("mediatype", "data"),
        ("collection", IA_COLLECTION),
        ("title", f"Iran Airport Flight Boards, snapshot of {date}"),
        (
            "description",
            "The public flight boards of Iran's airports, read every 10 minutes, with every change they showed. The "
            "boards keep no history. This is the weekly backup of the open dataset at https://github.com/airpor-ir. "
            f"{BUNDLES} has a git bundle of each airport's archive with its full history (git clone thr-archive.bundle); "
            "the CSV and Parquet files are one dataset of all airports, described in README.md. The compilation is "
            "licensed under CC BY 4.0, except the aircraft data, which has the terms of its sources (see README.md).",
        ),
        ("date", date),
        ("source", "https://github.com/airpor-ir"),
        ("licenseurl", DATA_LICENSE_URL),
        *(("subject", subject) for subject in ("flights", "aviation", "airports", "flight delays", "Iran", "open data")),
    ]


def upload(snapshot: Snapshot, access_key: str, secret_key: str, pause: float = PAUSE) -> str:
    """Send the snapshot as one item. The first refusal ends it."""
    identifier = f"{PREFIX}-{snapshot.date.replace('-', '')}"
    headers = {
        "Authorization": f"LOW {access_key}:{secret_key}",
        "x-amz-auto-make-bucket": "1",
        "x-archive-queue-derive": "0",
        **backup.ia_headers(metadata(snapshot.date)),
    }
    for number, path in enumerate(snapshot.paths):
        if number:
            time.sleep(pause)
        size = str(path.stat().st_size)
        url = f"{IA_S3_URL}/{identifier}/{urllib.parse.quote(path.name)}"
        backup.request("PUT", url, headers={**headers, "x-archive-size-hint": size}, data=path)
        print(f"sent {path.name} ({int(size):,} bytes)", flush=True)
    return identifier
