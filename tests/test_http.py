import gzip
import threading
from base64 import b64encode
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from board_archive.http import FetchError, LayoutError, fetch


@pytest.fixture
def server(monkeypatch):
    for name in ("http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.upper(), raising=False)
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, dict(self.headers)))
            self.send_response(403 if self.path == "/forbidden" else 200)
            self.send_header("Content-Encoding", "gzip")
            self.end_headers()
            self.wfile.write(gzip.compress("پرواز".encode()))

        def do_CONNECT(self):
            seen.append((self.path, dict(self.headers)))
            self.send_error(502)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"127.0.0.1:{httpd.server_port}", seen
    httpd.shutdown()


def test_compressed_answer(server):
    address, seen = server
    assert fetch(f"http://{address}/x", str) == "پرواز" and seen[0][1]["Accept-Encoding"] == "gzip"


def test_a_refusal_is_not_repeated(server):
    address, seen = server
    with pytest.raises(FetchError):
        fetch(f"http://{address}/forbidden", str, backoff=0)
    assert len(seen) == 1


def test_a_strange_page_is_asked_for_again(server):
    address, seen = server

    def parse(text):
        raise LayoutError("no tables")

    with pytest.raises(LayoutError):
        fetch(f"http://{address}/x", parse, backoff=0)
    assert len(seen) == 3


def test_proxy_with_a_password(server, capsys):
    address, seen = server
    with pytest.raises(FetchError):
        fetch("https://fids.airport.ir/2/", str, proxy=f"http://user:secret@{address}", retries=1)
    path, headers = seen[0]
    assert path == "fids.airport.ir:443"
    assert headers["Proxy-Authorization"] == "Basic " + b64encode(b"user:secret").decode()
    assert "secret" not in capsys.readouterr().err
