"""Download tests against a local HTTP server; no external network is used."""

import hashlib
import io
import socket
import threading
import time
import urllib.request
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from explab import cli, config, ingest

PAYLOAD = b"f0,treatment\n" + bytes(range(256)) * 9000
PAYLOAD_SHA = hashlib.sha256(PAYLOAD).hexdigest()

# Ignore any system proxy: the server is on this machine.
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


class FakeServer:
    """Answer requests from a script; the last step repeats."""

    def __init__(self) -> None:
        self.script: list[str | int] = ["ok"]
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.url = ""

    def next_step(self) -> str | int:
        return self.script.pop(0) if len(self.script) > 1 else self.script[0]


@pytest.fixture
def server() -> Iterator[FakeServer]:
    fake = FakeServer()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            fake.requests.append((self.path, dict(self.headers)))
            step = fake.next_step()
            if isinstance(step, int):
                self.send_error(step)
                return
            if step == "redirect":
                self.send_response(302)
                self.send_header("Location", "/moved")
                self.end_headers()
                return
            if step == "stall":
                time.sleep(0.5)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(PAYLOAD)))
            self.end_headers()
            self.wfile.write(PAYLOAD[: len(PAYLOAD) // 2] if step == "truncate" else PAYLOAD)

        def log_message(self, *args: object) -> None:
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    fake.url = f"http://127.0.0.1:{httpd.server_port}/file"
    yield fake
    httpd.shutdown()
    httpd.server_close()
    thread.join()


@pytest.fixture
def source(server, tmp_path) -> config.DataSource:
    return config.DataSource("Demo", server.url, PAYLOAD_SHA, tmp_path / "raw" / "demo.csv")


def fetch(source, **options) -> bool:
    options.setdefault("opener", OPEN)
    options.setdefault("sleep", lambda seconds: None)
    return ingest.fetch(source, **options)


def files_next_to(source) -> list[str]:
    return sorted(path.name for path in source.path.parent.iterdir())


def test_downloads_a_new_file(source, server):
    assert fetch(source) is True

    assert source.path.read_bytes() == PAYLOAD
    assert files_next_to(source) == ["demo.csv"]
    assert len(server.requests) == 1


def test_second_run_skips_without_a_request(source, server):
    fetch(source)
    before = source.path.stat().st_mtime_ns

    assert fetch(source) is False

    assert len(server.requests) == 1
    assert source.path.stat().st_mtime_ns == before


def test_user_agent_is_generic_on_every_request_and_nothing_secret_is_sent(source, server):
    server.script = ["redirect", "ok"]

    fetch(source)

    assert [path for path, _ in server.requests] == ["/file", "/moved"]
    for _, headers in server.requests:
        assert headers["User-Agent"] == "explab-ingest"
        assert "Authorization" not in headers
        assert "Cookie" not in headers


@pytest.mark.parametrize("status", [500, 503, 429])
def test_temporary_status_is_retried_with_growing_delays(source, server, status):
    server.script = [status, status, "ok"]
    delays: list[float] = []

    assert fetch(source, sleep=delays.append) is True

    assert source.path.read_bytes() == PAYLOAD
    assert len(server.requests) == 3
    assert delays == [2, 4]


def test_gives_up_after_the_last_attempt(source, server):
    server.script = [500]
    delays: list[float] = []

    with pytest.raises(ingest.IngestError, match="500"):
        fetch(source, attempts=4, sleep=delays.append)

    assert len(server.requests) == 4
    assert delays == [2, 4, 8]
    assert files_next_to(source) == []


@pytest.mark.parametrize("status", [403, 404])
def test_permanent_status_is_not_retried(source, server, status):
    server.script = [status]

    with pytest.raises(ingest.IngestError, match=str(status)):
        fetch(source)

    assert len(server.requests) == 1
    assert files_next_to(source) == []


def test_truncated_body_is_retried(source, server):
    server.script = ["truncate", "ok"]

    assert fetch(source) is True

    assert source.path.read_bytes() == PAYLOAD
    assert len(server.requests) == 2
    assert files_next_to(source) == ["demo.csv"]


def test_always_truncated_leaves_nothing_behind(source, server):
    server.script = ["truncate"]

    with pytest.raises(ingest.IngestError, match="thiếu dữ liệu"):
        fetch(source, attempts=2)

    assert files_next_to(source) == []


def test_timeout_is_retried(source, server):
    server.script = ["stall", "ok"]

    assert fetch(source, timeout=0.2) is True

    assert len(server.requests) == 2


def test_refused_connection_is_a_clear_error(source):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    offline = replace(source, url=f"http://127.0.0.1:{port}/file")

    with pytest.raises(ingest.IngestError, match="không kết nối được"):
        fetch(offline, attempts=2, timeout=5)

    assert files_next_to(offline) == []


def test_wrong_checksum_reports_both_values_and_is_not_placed(source, server):
    wrong = replace(source, sha256="0" * 64)

    with pytest.raises(ingest.IngestError) as error:
        fetch(wrong)

    assert "0" * 64 in str(error.value)
    assert PAYLOAD_SHA in str(error.value)
    assert len(server.requests) == 1
    assert files_next_to(wrong) == []


def test_stale_file_is_replaced_by_a_verified_download(source):
    source.path.parent.mkdir(parents=True)
    source.path.write_bytes(b"stale")

    assert fetch(source) is True

    assert source.path.read_bytes() == PAYLOAD


@pytest.mark.parametrize("step", [404, 500, "truncate"])
def test_stale_file_is_kept_when_the_download_fails(source, server, step):
    server.script = [step]
    source.path.parent.mkdir(parents=True)
    source.path.write_bytes(b"stale")

    with pytest.raises(ingest.IngestError):
        fetch(source, attempts=2)

    assert source.path.read_bytes() == b"stale"
    assert files_next_to(source) == ["demo.csv"]


class InterruptedBody(io.BytesIO):
    headers: dict[str, str] = {}

    def read(self, size: int = -1) -> bytes:
        if self.tell():
            raise KeyboardInterrupt
        return super().read(10)


def test_interrupt_removes_the_temporary_file(source):
    with pytest.raises(KeyboardInterrupt):
        fetch(source, opener=lambda request, timeout: InterruptedBody(PAYLOAD))

    assert files_next_to(source) == []


class ResetBody(InterruptedBody):
    def read(self, size: int = -1) -> bytes:
        raise ConnectionResetError("reset by peer")


def test_connection_reset_while_reading_is_retried(source):
    complete = urllib.request.addinfourl(io.BytesIO(PAYLOAD), {}, source.url)
    responses = [ResetBody(), complete]

    assert fetch(source, opener=lambda request, timeout: responses.pop(0)) is True

    assert source.path.read_bytes() == PAYLOAD


def test_disk_error_is_not_retried(source, server, monkeypatch):
    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(ingest.os, "replace", fail)

    with pytest.raises(OSError, match="disk full"):
        fetch(source)

    assert len(server.requests) == 1
    assert files_next_to(source) == []


def test_run_reports_download_then_skip(source, capsys):
    assert ingest.run(sources=[source], opener=OPEN) == 0
    assert "đã tải" in capsys.readouterr().out

    assert ingest.run(sources=[source], opener=OPEN) == 0
    assert "bỏ qua" in capsys.readouterr().out


def test_run_turns_an_expected_error_into_a_message(source, server, capsys):
    server.script = [404]

    code = ingest.run(sources=[source], opener=OPEN)

    err = capsys.readouterr().err
    assert code == 1
    assert "Lỗi" in err and "404" in err and "Traceback" not in err


def test_run_reports_an_unwritable_destination(source, tmp_path, capsys):
    blocker = tmp_path / "not-a-directory"
    blocker.write_bytes(b"")

    code = ingest.run(sources=[replace(source, path=blocker / "demo.csv")], opener=OPEN)

    assert code == 1
    assert "Lỗi" in capsys.readouterr().err


def test_run_reports_an_interrupt(source, capsys):
    code = ingest.run(sources=[source], opener=lambda request, timeout: InterruptedBody(PAYLOAD))

    assert code == 130
    assert "dừng" in capsys.readouterr().err


def test_cli_ingest_calls_run(monkeypatch):
    monkeypatch.setattr(ingest, "run", lambda: 7)

    assert cli.main(["ingest"]) == 7


def test_configured_sources_are_pinned():
    criteo, asos = config.SOURCES

    assert "/resolve/2424920019e49d52d72c13ac1143ec5d53af276b/" in criteo.url
    assert criteo.sha256 == "2716e1bf0fd157a93b5bf86924d9088419dfbac2022c6cd90030220634f616dc"
    assert criteo.path == config.RAW_DIR / "criteo" / "criteo-research-uplift-v2.1.csv.gz"
    assert asos.url.endswith("/osfstorage/61295e4185c905012b6e00fe")
    assert asos.sha256 == "aa0cc3f8304fac545f232ec0bc363373f932919f6e72e28908958bc10651ce22"
    assert asos.path == config.RAW_DIR / "asos" / "asos_digital_experiments_dataset.csv"
