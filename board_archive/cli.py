"""Command line entry point: ``python -m board_archive <command>``."""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .airports import CODE_ROOT, airport_of, airports
from .store import TEHRAN, Archive


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m board_archive", description="Maintain the archive of an airport's flight board."
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the archive directory (default: this one)")
    commands = parser.add_subparsers(dest="command", required=True)

    poll = commands.add_parser("poll", help="read the board and merge it into the day files")
    poll.add_argument("--count", type=_positive_int, default=1, help="how many times to read the board (default: 1)")
    poll.add_argument(
        "--interval", type=float, default=600.0, help="seconds from the start of one reading to the next (default: 600)"
    )
    poll.add_argument("--timeout", type=float, default=30.0, help="seconds to wait for the site (default: 30)")

    commands.add_parser("aggregate", help="rewrite the monthly `full` files")
    artifacts = commands.add_parser("artifacts", help="write the release files")
    artifacts.add_argument("--out", type=Path, help="the output directory (default: artifact/ in the archive)")
    commands.add_parser("verify", help="check that every day file is well-formed and both calendars agree")
    commands.add_parser("aircraft", help="match the flights of the last days to the aircraft that flew them")
    feeds = commands.add_parser("feeds", help="write the RSS feeds")
    feeds.add_argument("--out", type=Path, help="the output directory (default: _site/ in the archive)")

    backup = commands.add_parser("backup", help="copy the archive to Zenodo, the Internet Archive or Software Heritage")
    backup.add_argument(
        "target", choices=["snapshot", "zenodo", "internet-archive", "software-heritage"], help="what to do"
    )
    backup.add_argument("--dir", type=Path, help="the snapshot directory (default: backup/ in the archive)")
    backup.add_argument("--create", action="store_true", help="zenodo: publish a new record from .zenodo.json")

    # These are for the archiver repository itself, not for one archive.
    commands.add_parser("gather", help="gather what adsb.lol and Flightradar24 heard, for all archives")
    commands.add_parser("fresh", help="fail if any archive was hardly read in the last hours")
    dataset = commands.add_parser("dataset", help="put the release files of all archives together into one dataset")
    dataset.add_argument("--out", type=Path, help="the output directory (default: _dataset/ in this repository)")
    scaffold = commands.add_parser("scaffold", help="write the README, workflows and settings of every archive")
    scaffold.add_argument("out", type=Path, help="the directory that holds the archive repositories")

    args = parser.parse_args(argv)
    return globals()[f"_{args.command}"](Archive(args.root), args)


def _positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def _poll(archive: Archive, args: argparse.Namespace) -> int:
    from .boards import read_board
    from .http import BoardError
    from .store import observe, timestamp

    airport = airport_of(archive.root)
    succeeded = 0
    for reading in range(args.count):
        started = time.monotonic()
        moment = datetime.now(TEHRAN)
        try:
            board = read_board(airport, moment, timeout=args.timeout)
            print(f"{timestamp(moment)} {airport.iata}: {observe(archive, board, moment)}", flush=True)
            _report_unknown(board)
            succeeded += 1
        except BoardError as error:
            print(f"::error::{timestamp(moment)} reading failed: {error}", file=sys.stderr, flush=True)
        if reading + 1 < args.count:
            time.sleep(max(0.0, args.interval - (time.monotonic() - started)))
    print(f"{succeeded} of {args.count} readings succeeded")
    return 0 if succeeded else 1


def _report_unknown(board: dict) -> None:
    """Names and statuses without an English one, to be added to names.py or the board's module."""
    unknown = {
        f"{field} {value['fa']}"
        for rows in board.values()
        for row in rows
        for field in ("airline", "airport", "dispatch_status", "remark")
        if (value := row.record.get(field)) and value.get("fa") and not value.get("en")
    }
    if unknown:
        print(f"::notice::no English name for: {', '.join(sorted(unknown))}")


def _aggregate(archive: Archive, args: argparse.Namespace) -> int:
    from .build import aggregate

    for path in aggregate(archive):
        print(f"wrote {path.relative_to(archive.root)}")
    return 0


def _artifacts(archive: Archive, args: argparse.Namespace) -> int:
    from .build import artifacts

    for path in artifacts(archive, args.out or archive.root / "artifact"):
        print(f"wrote {path} ({path.stat().st_size:,} bytes)")
    return 0


def _verify(archive: Archive, args: argparse.Namespace) -> int:
    from .verify import verify

    report = verify(archive)
    for warning in report.warnings:
        print(f"warning: {warning}")
    for error in report.errors:
        print(f"error: {error}", file=sys.stderr)
    print(
        f"{report.days} days, {report.flights} flights, {report.readings} readings, "
        f"{len(report.errors)} errors, {len(report.warnings)} warnings"
    )
    return 0 if report.ok else 1


def _aircraft(archive: Archive, args: argparse.Namespace) -> int:
    from .aircraft import AircraftError, update

    try:
        print(update(archive, airport_of(archive.root), datetime.now(TEHRAN).date()))
    except AircraftError as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    return 0


def _feeds(archive: Archive, args: argparse.Namespace) -> int:
    from .feeds import write_feeds

    written = write_feeds(archive, airport_of(archive.root), args.out or archive.root / "_site")
    print(f"wrote {len(written)} files")
    return 0


def _gather(archive: Archive, args: argparse.Namespace) -> int:
    from .gather import gather

    return 0 if gather(archive.root, datetime.now(timezone.utc).date()) else 1


def _fresh(archive: Archive, args: argparse.Namespace) -> int:
    from .freshness import check

    stale = check(list(airports().values()), datetime.now(TEHRAN))
    if stale:
        print(f"::error::hardly read any more: {', '.join(stale)}. Check the trigger, its token and their Poll runs.")
    return 1 if stale else 0


def _dataset(archive: Archive, args: argparse.Namespace) -> int:
    from .dataset import DatasetError, build

    try:
        rows = build(args.out or CODE_ROOT / "_dataset", dataset_id=os.environ.get("KAGGLE_DATASET", ""))
    except DatasetError as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    active = [row for row in rows if row["flights"] != "0"]
    print(f"{sum(int(row['flights']) for row in active):,} flights at {len(active)} of {len(rows)} airports")
    return 0


def _scaffold(archive: Archive, args: argparse.Namespace) -> int:
    from .scaffold import scaffold

    for airport in airports().values():
        changed = scaffold(airport, args.out / airport.repo, CODE_ROOT)
        print(f"{airport.repo}: {', '.join(changed) or 'up to date'}")
    return 0


def _backup(archive: Archive, args: argparse.Namespace) -> int:
    from . import backup

    airport = airport_of(archive.root)
    directory = args.dir or archive.root / "backup"

    def skip(reason: str) -> int:
        # A GitHub annotation, so a backup that never runs shows up on the run's summary page.
        print(f"::warning::{args.target} backup skipped: {reason}")
        return 0

    try:
        if args.target == "snapshot":
            for path in backup.make_snapshot(archive, directory).paths:
                print(f"wrote {path} ({path.stat().st_size:,} bytes)")
            return 0

        if args.target == "software-heritage":
            answer = backup.software_heritage(airport.repository, token=backup.env("SWH_TOKEN"))
            print(
                f"Software Heritage save request {answer.get('id')} for {airport.repository}: "
                f"{answer.get('save_request_status')}, task {answer.get('save_task_status')}"
            )
            return 0 if answer.get("save_request_status") != "rejected" else 1

        if args.target == "zenodo":
            token = backup.env("ZENODO_TOKEN")
            deposition = backup.env("ZENODO_DEPOSITION_ID")
            if not token:
                return skip("the ZENODO_TOKEN secret is not set")
            if not deposition and not args.create:
                return skip("the ZENODO_DEPOSITION_ID variable is not set (run once with --create to make the record)")
            snapshot = backup.load_snapshot(directory)
            record = backup.zenodo(
                snapshot,
                token=token,
                deposition_id=deposition,
                metadata_path=archive.root / ".zenodo.json",
                base_url=backup.env("ZENODO_URL") or backup.ZENODO_URL,
                create=args.create and not deposition,
            )
            links = record.get("links", {})
            print(f"published Zenodo version {snapshot.date}: {links.get('html') or links.get('record_html')}")
            print(f"DOI {record.get('doi')}, record {record.get('id')}, concept DOI {record.get('conceptdoi')}")
            if not deposition:
                print(f"::notice::Set the ZENODO_DEPOSITION_ID repository variable to {record.get('id')}")
            return 0

        access, secret = backup.env("IA_ACCESS_KEY"), backup.env("IA_SECRET_KEY")
        if not access or not secret:
            return skip("the IA_ACCESS_KEY and IA_SECRET_KEY secrets are not set")
        identifier = backup.internet_archive(
            backup.load_snapshot(directory),
            access_key=access,
            secret_key=secret,
            airport=airport,
            prefix=os.environ.get("IA_ITEM_PREFIX") or None,
            collection=backup.env("IA_COLLECTION") or backup.IA_COLLECTION,
        )
        print(f"uploaded https://archive.org/details/{identifier}")
        # The Wayback captures are a bonus: one that fails does not fail the backup.
        for url in backup.wayback_urls(airport):
            try:
                answer = backup.wayback_save(url, access_key=access, secret_key=secret)
                print(f"Wayback Machine capture of {url}: {answer.get('job_id') or answer.get('message')}")
            except backup.BackupError as error:
                print(f"::warning::Wayback Machine capture of {url} failed: {error}")
        return 0
    except backup.BackupError as error:
        print(f"::error::{args.target} backup failed: {error}", file=sys.stderr)
        return 1
