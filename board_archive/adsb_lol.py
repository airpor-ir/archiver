"""Reading the daily history of the adsb.lol receiver network.

adsb.lol publishes everything it heard on a UTC day as one tar file of about 3.5 GB, a few hours after that
day ends. It is read over HTTP without storing it. It starts with about 1 GB of heatmaps, which are skipped, and
then holds one gzipped JSON trace per aircraft (see "Trace JSONs" in
https://github.com/wiedehopf/readsb/blob/dev/README-json.md).
"""

from __future__ import annotations

import gzip
import io
import json
import os
import re
import tarfile
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

from .aircraft import Leg, iranian_registration, normal_callsign
from .http import user_agent

ADSB_LOL = "adsb.lol"

RELEASE_URL = "https://api.github.com/repos/adsblol/globe_history_{year}/releases/tags/{tag}"
RELEASE_TAG = "v{day:%Y.%m.%d}-planes-readsb-{server}-0"

# The staging server's copy is used only when production has none by this many days after the day.
STAGING_AFTER = timedelta(days=2)

# Two positions further apart than this are not joined: the callsign may have changed in between.
MAX_GAP = 3600.0


class AdsbLolError(Exception):
    """The history of adsb.lol could not be read."""



def _request(url: str, headers: dict[str, str] | None = None, timeout: float = 60.0) -> Any:
    return urllib.request.urlopen(
        urllib.request.Request(url, headers={"User-Agent": user_agent(), **(headers or {})}), timeout=timeout
    )


def find_release(day: date, today: date) -> dict[str, Any] | None:
    """The adsb.lol release of a UTC day, or ``None`` if it is not published (yet)."""
    servers = ["prod"] + (["staging"] if today - day >= STAGING_AFTER else [])
    # The token only raises GitHub's rate limit, which the shared addresses of Actions runners use up.
    token = os.environ.get("GITHUB_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    for server in servers:
        tag = RELEASE_TAG.format(day=day, server=server)
        try:
            with _request(RELEASE_URL.format(year=day.year, tag=tag), headers) as response:
                release = json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                continue
            raise AdsbLolError(f"{tag}: HTTP {error.code}") from error
        except (OSError, ValueError) as error:
            raise AdsbLolError(f"{tag}: {error}") from error
        if release.get("assets"):
            return release
    return None


class RemoteFile(io.RawIOBase):
    """The parts of a split file as one seekable file, read over HTTP.

    A jump ahead starts a new request instead of downloading what is in between, and a connection
    that breaks is resumed where it stopped.
    """

    SKIP = 4 << 20
    RETRIES = 5

    def __init__(self, parts: list[tuple[str, int]], *, open_url: Any = _request, pause: float = 5.0) -> None:
        self.parts = parts
        self.size = sum(size for _, size in parts)
        self.position = 0
        self._open = open_url
        self._pause = pause
        self._response: Any = None
        self._at = 0  # where the open response is
        self._part_end = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.position

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        self.position = offset + {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}[whence]
        return self.position

    def readinto(self, buffer: Any) -> int:
        failures = 0
        while self.position < self.size:
            try:
                self._connect()
                data = self._response.read(min(len(buffer), self._part_end - self._at))
                if not data:
                    raise OSError("the connection ended early")
            except AdsbLolError:
                raise
            except Exception as error:  # http.client raises its own errors next to OSError
                if isinstance(error, urllib.error.HTTPError) and error.code < 500:
                    raise AdsbLolError(f"download failed: HTTP {error.code}") from error
                self._disconnect()
                failures += 1
                if failures > self.RETRIES:
                    raise AdsbLolError(f"download failed at byte {self.position:,}: {error}") from error
                time.sleep(self._pause * failures)
                continue
            self._at += len(data)
            self.position = self._at
            buffer[: len(data)] = data
            return len(data)
        return 0

    def _connect(self) -> None:
        if self._response is not None and self._at <= self.position < self._part_end:
            if self.position - self._at <= self.SKIP:
                while self._at < self.position:
                    skipped = self._response.read(self.position - self._at)
                    if not skipped:
                        raise OSError("the connection ended early")
                    self._at += len(skipped)
                return
        self._disconnect()
        start = 0
        for url, size in self.parts:
            if self.position < start + size:
                offset = self.position - start
                self._response = self._open(url, {"Range": f"bytes={offset}-"} if offset else None)
                if offset and self._response.status != 206:
                    raise AdsbLolError("the server does not resume downloads")
                self._at = self.position
                self._part_end = start + size
                return
            start += size

    def _disconnect(self) -> None:
        if self._response is not None:
            self._response.close()
            self._response = None

    def close(self) -> None:
        self._disconnect()
        super().close()


_FLIGHT = re.compile(rb'"flight":\s*"([^"]*)"')


def read_legs(file: Any, wanted: set[str]) -> tuple[list[Leg], int]:
    """The legs flown under the wanted callsigns in a history tar, and how many traces it held."""
    legs: list[Leg] = []
    traces = 0
    try:
        with tarfile.open(fileobj=file, mode="r:") as tar:
            for member in tar:
                if not member.isfile() or "/trace_full_" not in member.name:
                    continue
                stream = tar.extractfile(member)
                body = stream.read() if stream else b""
                traces += 1
                if body[:2] == b"\x1f\x8b":
                    body = gzip.decompress(body)
                # Parsing every trace takes most of the time, and almost none has a wanted callsign.
                if any(normal_callsign(m.decode("ascii", "replace")) in wanted for m in _FLIGHT.findall(body)):
                    legs += [leg for leg in trace_legs(json.loads(body)) if leg.callsign in wanted]
    except (tarfile.TarError, EOFError, gzip.BadGzipFile, ValueError) as error:
        raise AdsbLolError(f"the history is damaged or its layout changed: {error}") from error
    if not traces:
        raise AdsbLolError("the history holds no traces; its layout may have changed")
    return legs, traces


def trace_legs(trace: dict[str, Any]) -> Iterator[Leg]:
    """Split the trace of one aircraft into the legs it flew, one per callsign.

    A trace lists positions, and only some of them carry the callsign, which holds until the next
    one that does or until the aircraft was out of sight for a while.
    """
    icao24 = trace["icao"].lower()
    registration = trace.get("r") or iranian_registration(icao24)
    callsign, start, end = "", 0.0, 0.0

    def leg() -> Leg:
        return Leg(callsign, icao24, registration, trace.get("t") or None, start, end, ADSB_LOL)

    for point in trace["trace"]:
        moment = trace["timestamp"] + point[0]
        details = point[8] if len(point) > 8 and isinstance(point[8], dict) else {}
        heard = normal_callsign(details.get("flight"))
        if callsign and (moment - end > MAX_GAP or (heard and heard != callsign)):
            yield leg()
            callsign = ""
        if heard and not callsign:
            callsign, start = heard, moment
        end = moment
    if callsign:
        yield leg()


def read_day(day: date, wanted: set[str], today: date) -> tuple[list[Leg], int] | None:
    """The legs of the wanted callsigns on a UTC day, or ``None`` if adsb.lol has not published it."""
    release = find_release(day, today)
    if release is None:
        return None
    parts = [(asset["browser_download_url"], asset["size"]) for asset in sorted(release["assets"], key=lambda a: a["name"])]
    with io.BufferedReader(RemoteFile(parts), 1 << 20) as file:
        return read_legs(file, wanted)
