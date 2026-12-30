"""Downloading a board, with retries and a log that says what went wrong."""

from __future__ import annotations

import gzip
import http.client
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any, TypeVar

import certifi

# A neutral default. Set BOARD_ARCHIVE_USER_AGENT to identify a deployment (for example with a contact URL).
DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; flight-board-archiver/1.0)"

T = TypeVar("T")


class BoardError(Exception):
    """The board could not be read."""


class FetchError(BoardError):
    """The board could not be downloaded (network trouble or an HTTP error)."""


class LayoutError(BoardError):
    """The response no longer has the layout this package expects."""


def user_agent() -> str:
    return os.environ.get("BOARD_ARCHIVE_USER_AGENT") or DEFAULT_USER_AGENT


class _SameSiteRedirects(urllib.request.HTTPRedirectHandler):
    """Refuses redirects to another host, which would be an error page or a block page."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            raise urllib.error.URLError(f"HTTP {code} redirect to {new.scheme}://{new.netloc}{new.path}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_url(request: urllib.request.Request, timeout: float, proxy: str | None = None) -> Any:
    # Mozilla's current list of authorities. That of the system may lack Certum's root, which signs airport.ir.
    secure = urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where()))
    handlers: list[Any] = [_SameSiteRedirects, secure]
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(*handlers).open(request, timeout=timeout)


_IP_ADDRESS = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b|(?<![\w:])(?:[0-9a-f]{0,4}:){3,7}[0-9a-f]{0,4}(?![\w:])", re.I)


def without_addresses(text: str) -> str:
    """A text on one line without IP addresses. The logs are public, and an error may name a proxy."""
    return _IP_ADDRESS.sub("[IP]", " ".join(text.split()))


def fetch(
    url: str,
    parse: Callable[[str], T],
    *,
    data: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    proxy: str | None = None,
    timeout: float = 30.0,
    retries: int = 3,
    backoff: float = 5.0,
) -> T:
    """Download a page and parse it. A page that cannot be parsed is asked for again, too."""
    error: Exception | None = None
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    for attempt in range(retries):
        if attempt:
            time.sleep(backoff * 2 ** (attempt - 1))
        answer = ""
        try:
            sent = {"User-Agent": user_agent(), "Accept-Encoding": "gzip", **(headers or {})}
            with open_url(urllib.request.Request(url, data=body, headers=sent), timeout, proxy) as response:
                content = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    content = gzip.decompress(content)
                text = content.decode("utf-8")
                answer = f"; HTTP {response.status}, {len(text)} characters: {ascii(without_addresses(text)[:300])}"
            return parse(text)
        except (BoardError, OSError, EOFError, http.client.HTTPException, UnicodeDecodeError) as failure:
            error = failure
        print(
            f"attempt {attempt + 1} of {retries}: {without_addresses(str(error))}{answer}", file=sys.stderr, flush=True
        )
        # A 4xx other than 429 will not get better by asking again.
        if isinstance(error, urllib.error.HTTPError) and 400 <= error.code < 500 and error.code != 429:
            break
        if isinstance(getattr(error, "reason", None), ssl.SSLCertVerificationError):
            break
    if isinstance(error, BoardError):
        raise error
    raise FetchError(f"could not fetch the board: {without_addresses(str(error))}")
