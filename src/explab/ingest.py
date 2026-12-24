"""Download the raw data files and verify them by SHA-256.

A download goes to a temporary file next to its destination and is renamed into
place only after the checksum matches, so the destination never holds a partial
or unexpected file. Files are processed in blocks and stored byte for byte.
"""

import hashlib
import http.client
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, BinaryIO

from explab import config

USER_AGENT = "explab-ingest"
CHUNK_BYTES = 1 << 20
ATTEMPTS = 5
BACKOFF_SECONDS = 2.0
TIMEOUT_SECONDS = 60.0
# Besides every 5xx: request timeout and rate limit.
RETRY_STATUSES = frozenset({408, 429})

EXIT_FAILED = 1
EXIT_INTERRUPTED = 130

Opener = Callable[..., Any]
Sleep = Callable[[float], None]


class IngestError(Exception):
    """A download failed for a reason that the message explains."""


class _TransientError(IngestError):
    """A failure that may not happen again on the next attempt."""


def sha256_of(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def fetch(
    source: config.DataSource,
    *,
    opener: Opener = urllib.request.urlopen,
    sleep: Sleep = time.sleep,
    attempts: int = ATTEMPTS,
    timeout: float = TIMEOUT_SECONDS,
) -> bool:
    """Make `source.path` hold the expected file.

    Return False if it already did, True if it was downloaded. An existing file
    with another checksum is replaced only by a verified download.
    """
    if source.path.is_file() and sha256_of(source.path) == source.sha256:
        return False
    source.path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, attempts + 1):
        try:
            _download_once(source, opener, timeout)
            return True
        except _TransientError as error:
            if attempt == attempts:
                raise IngestError(f"{error} (đã thử {attempts} lần)") from error
            delay = BACKOFF_SECONDS * 2 ** (attempt - 1)
            print(f"{source.name}: {error}. Thử lại sau {delay:g} giây.", file=sys.stderr)
            sleep(delay)
    raise ValueError("attempts must be at least 1")


def _download_once(source: config.DataSource, opener: Opener, timeout: float) -> None:
    handle, name = tempfile.mkstemp(
        dir=source.path.parent, prefix=f"{source.path.name}.", suffix=".part"
    )
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as file:
            digest = _copy(source.url, file, opener, timeout)
        if digest != source.sha256:
            raise IngestError(f"sai mã SHA-256: mong đợi {source.sha256}, nhận được {digest}")
        os.replace(temporary, source.path)
    finally:
        # Also runs on Ctrl+C. After a successful rename there is nothing left.
        temporary.unlink(missing_ok=True)


def _copy(url: str, file: BinaryIO, opener: Opener, timeout: float) -> str:
    """Stream `url` into `file` and return the SHA-256 of what was received.

    Only network calls are inside the `try` blocks: a local write error such as
    a full disk must not be retried.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        response = opener(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        error.close()
        kind = _TransientError if _is_temporary(error.code) else IngestError
        raise kind(f"máy chủ trả mã HTTP {error.code}") from error
    except (OSError, http.client.HTTPException) as error:
        raise _TransientError(f"không kết nối được: {error}") from error

    digest = hashlib.sha256()
    received = 0
    with response:
        expected = response.headers.get("Content-Length")
        while True:
            try:
                block = response.read(CHUNK_BYTES)
            except (OSError, http.client.HTTPException) as error:
                raise _TransientError(f"đứt kết nối khi đang tải: {error!r}") from error
            if not block:
                break
            file.write(block)
            digest.update(block)
            received += len(block)
    # `read(n)` returns an empty block, without raising, when the server closes early.
    if expected is not None and received < int(expected):
        raise _TransientError(f"thiếu dữ liệu: nhận {received} trên {expected} byte")
    return digest.hexdigest()


def _is_temporary(status: int) -> bool:
    return status >= 500 or status in RETRY_STATUSES


def run(
    *,
    sources: Sequence[config.DataSource] = config.SOURCES,
    opener: Opener = urllib.request.urlopen,
) -> int:
    """Fetch every source, stop at the first failure and return an exit code."""
    for source in sources:
        try:
            downloaded = fetch(source, opener=opener)
        except (IngestError, OSError) as error:
            print(f"Lỗi khi nạp {source.name}: {error}", file=sys.stderr)
            return EXIT_FAILED
        except KeyboardInterrupt:
            print(f"Đã dừng khi đang nạp {source.name}.", file=sys.stderr)
            return EXIT_INTERRUPTED
        status = "đã tải" if downloaded else "đã có, đúng mã, bỏ qua"
        print(f"{source.name}: {status} ({source.path})")
    return 0
