"""The downloader against a local server that stalls, drops connections and corrupts data."""

import hashlib
import http.server
import random
import threading
import time

import pytest

from kontholab import downloads

DATA = random.Random(7).randbytes(3_000_000)


class Handler(http.server.BaseHTTPRequestHandler):
    drop_after = None  # cut every reply after this many bytes
    dead = False
    corrupt = False
    crawl = 0  # this many replies send a little and then only drip
    served = 0

    def do_GET(self):
        cls = type(self)
        if cls.dead:
            self.connection.close()
            return
        start, end = (int(n) for n in self.headers["Range"].removeprefix("bytes=").split("-"))
        body = bytearray(DATA[start : end + 1])
        if cls.corrupt:
            body[0] ^= 0xFF
        self.send_response(206)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if cls.crawl > 0:
            cls.crawl -= 1
            try:
                for i in range(0, len(body), 16 * 1024):
                    self.wfile.write(body[i : i + 16 * 1024])
                    self.wfile.flush()
                    time.sleep(0.15)
            except OSError:
                pass  # the downloader gave up on us, as it should
            return
        body = body[: cls.drop_after] if cls.drop_after else body
        cls.served += len(body)
        self.wfile.write(body)
        self.wfile.flush()
        self.close_connection = True

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    for name, value in {"drop_after": None, "dead": False, "corrupt": False, "crawl": 0, "served": 0}.items():
        setattr(Handler, name, value)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{httpd.server_port}/file"
    monkeypatch.setattr(downloads.RemoteFile, "url", property(lambda self: address))
    monkeypatch.setattr(downloads, "PIECE", 500_000)
    monkeypatch.setattr(downloads, "SPARE_DISK", 0)
    monkeypatch.setattr(downloads, "TRIES", 2)
    yield httpd
    httpd.shutdown()


def remote(sha=None):
    return downloads.RemoteFile("r", "v", "model.bin", len(DATA), sha or hashlib.sha256(DATA).hexdigest(), "pkg")


def test_downloads_and_reports_progress(server, tmp_path):
    seen = []
    downloads.download([remote()], tmp_path, lambda done, total: seen.append((done, total)))
    assert (tmp_path / "pkg/model.bin").read_bytes() == DATA
    assert seen[-1] == (len(DATA), len(DATA))
    assert not list(tmp_path.rglob("*.part")) and not list(tmp_path.rglob("*.pieces"))


def test_continues_from_last_byte_when_connection_drops(server, tmp_path):
    Handler.drop_after = 70_000  # every reply dies long before the piece is complete
    downloads.download([remote()], tmp_path)
    assert (tmp_path / "pkg/model.bin").read_bytes() == DATA
    assert Handler.served < len(DATA) * 1.1  # nothing was fetched twice


def test_a_crawling_connection_is_replaced(server, tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "SLOW_AFTER", 0.4)
    Handler.crawl = 2
    started = time.monotonic()
    downloads.download([remote()], tmp_path)
    assert (tmp_path / "pkg/model.bin").read_bytes() == DATA
    assert time.monotonic() - started < 3  # a 500 kB piece would have needed 4.6 s at that pace


def test_finished_pieces_survive_a_failed_attempt(server, tmp_path, monkeypatch):
    monkeypatch.setattr(downloads, "WORKERS", 1)
    original = downloads._FileJob.fetch

    def die_on_third(self, index, *args):
        if index == 2:
            Handler.dead = True
        return original(self, index, *args)

    monkeypatch.setattr(downloads._FileJob, "fetch", die_on_third)
    with pytest.raises(downloads.DownloadError, match="kept"):
        downloads.download([remote()], tmp_path)
    monkeypatch.setattr(downloads._FileJob, "fetch", original)
    assert downloads.left([remote()], tmp_path) == len(DATA) - 1_000_000
    Handler.dead, Handler.served = False, 0
    downloads.download([remote()], tmp_path)
    assert (tmp_path / "pkg/model.bin").read_bytes() == DATA
    assert Handler.served == len(DATA) - 1_000_000  # the first two pieces were not fetched again
    assert downloads.left([remote()], tmp_path) == 0


def test_damaged_file_is_rejected_and_removed(server, tmp_path):
    Handler.corrupt = True
    with pytest.raises(downloads.DownloadError, match="damaged"):
        downloads.download([remote()], tmp_path)
    assert not list(tmp_path.rglob("model.bin*"))


def test_stop_and_disk_space(server, tmp_path, monkeypatch):
    stop = threading.Event()
    stop.set()
    with pytest.raises(downloads.Cancelled):
        downloads.download([remote()], tmp_path, stop=stop)
    monkeypatch.setattr(downloads, "SPARE_DISK", 10**15)
    with pytest.raises(downloads.DownloadError, match="disk space"):
        downloads.download([remote()], tmp_path / "other")


def test_asking_what_is_left_leaves_nothing_behind(tmp_path):
    folder = tmp_path / "models"
    assert downloads.left([remote(), remote()], folder) == 2 * len(DATA) and not folder.exists()


@pytest.mark.parametrize(
    "repo, address",
    [
        ("maker/model", "https://huggingface.co/maker/model/resolve/v1/a/b.bin"),
        ("https://github.com/maker/tool", "https://github.com/maker/tool/releases/download/v1/a/b.bin"),
        ("https://files.example/packages", "https://files.example/packages/a/b.bin"),
    ],
)
def test_where_a_file_comes_from(repo, address):
    assert downloads.RemoteFile(repo, "v1", "a/b.bin", 1, "", "pkg").url == address
