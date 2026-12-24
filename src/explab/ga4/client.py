"""The only way this project talks to BigQuery.

Every query goes through `BigQuery.run_query`: a dry run first, the estimated
size is printed, and the real run carries `maximum_bytes_billed`.

Sign-in uses the OAuth desktop flow of `pydata-google-auth`, so gcloud is not
needed. That library (read from its source, `cache.py`) stores the refresh token
in `%APPDATA%\\pydata\\pydata_google_credentials.json` on Windows and in
`~/.config/pydata/pydata_google_credentials.json` elsewhere, both outside this
repository. Its docstring mentions an extra `.config` folder on Windows; the code
does not add one.

Sizes are binary (1 GiB = 1024**3 bytes), the unit of the BigQuery free tier.

The Google libraries are development dependencies and are imported inside the
functions, so that the command line and the web app load without them.

Error messages never include the project ID, an e-mail address or a token.
"""

import contextlib
import os
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

SCOPES = ("https://www.googleapis.com/auth/bigquery",)
PROJECT_ENV_VAR = "GCP_PROJECT_ID"
LOCATION = "US"  # where the public GA4 sample lives

GIB = 1024**3
DEFAULT_MAX_BYTES = 5 * GIB
# The free tier is 1 TiB of queries a month. A ceiling of 20 GiB means that even
# a mistaken cap cannot spend more than 2% of it in one query.
MAX_BYTES_CEILING = 20 * GIB

REQUEST_TIMEOUT_SECONDS = 60  # one HTTP request
RETRY_TIMEOUT_SECONDS = 120  # all retries of one request
JOB_TIMEOUT_SECONDS = 300  # one query, also enforced by the server

MISSING_PROJECT_MESSAGE = f"""Chưa có biến môi trường {PROJECT_ENV_VAR}.
Cách thiết lập (miễn phí, không cần thẻ):
  1. Mở https://console.cloud.google.com/bigquery và đăng nhập Google.
  2. Bấm "Create project". Không bật billing; trang BigQuery hiện chữ "Sandbox" là đúng.
  3. Chép Project ID (không phải tên project).
  4. Chép .env.example thành .env và điền {PROJECT_ENV_VAR}=<Project ID>.
  5. Chạy: uv run --env-file .env explab ga4 login"""
MISSING_LIBRARY_MESSAGE = "Chưa cài thư viện BigQuery (nằm trong nhóm phụ thuộc dev). Chạy: uv sync"
NOT_SIGNED_IN_MESSAGE = (
    "Chưa đăng nhập BigQuery hoặc phiên đăng nhập đã hết hiệu lực. "
    "Chạy: uv run --env-file .env explab ga4 login"
)
NO_PERMISSION_MESSAGE = (
    "Tài khoản này không có quyền. Kiểm tra Project ID trong .env, rồi đăng nhập lại "
    "bằng đúng tài khoản: uv run --env-file .env explab ga4 login"
)
API_DISABLED_MESSAGE = (
    "Project chưa bật BigQuery API. Mở https://console.cloud.google.com/bigquery, "
    "chọn đúng project, bật API rồi đợi vài phút và chạy lại."
)
QUOTA_MESSAGE = (
    "Đã hết hạn mức BigQuery. Hạn mức miễn phí là 1 TiB truy vấn mỗi tháng; "
    "đợi hạn mức được cấp lại rồi chạy tiếp. Không cần bật billing."
)
NOT_FOUND_MESSAGE = "Không tìm thấy project hoặc bảng. Kiểm tra Project ID trong .env và tên bảng."
NETWORK_MESSAGE = "Không kết nối được tới Google. Kiểm tra mạng rồi chạy lại."
TIMEOUT_MESSAGE = "Chờ BigQuery quá lâu nên đã dừng. Kiểm tra mạng rồi chạy lại."
SERVER_MESSAGE = "Máy chủ Google đang lỗi. Đợi vài phút rồi chạy lại."
CAP_MESSAGE = "BigQuery từ chối vì truy vấn vượt trần dung lượng. Chưa quét dữ liệu."
PORT_MESSAGE = "Không mở được cổng 8080-8179 trên máy để nhận kết quả đăng nhập."

_SECRET_PATTERNS = (
    (re.compile(r"https?://\S+"), "<url>"),
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "<email>"),
    (re.compile(r"(?i)bearer\s+\S+"), "<token>"),
    (re.compile(r"ya29\.[\w.-]+|1//[\w-]+|eyJ[\w-]+\.[\w.-]+"), "<token>"),
    (re.compile(r"(projects/)[^/\s]+"), r"\1<project>"),
    (re.compile(r"\b\d{9,}\b"), "<number>"),  # project numbers
)


class BigQueryError(Exception):
    """A failure with a short Vietnamese message that is safe to print."""


@dataclass(frozen=True)
class QueryResult:
    """Outcome of one query. `rows` is None when only the dry run was asked for."""

    estimated_bytes: int
    max_bytes: int
    billed_bytes: int | None
    rows: tuple[dict[str, Any], ...] | None


def format_bytes(size: int) -> str:
    """Format a byte count with a binary unit and a Vietnamese decimal comma."""
    for unit, factor in (("GiB", GIB), ("MiB", 1024**2), ("KiB", 1024)):
        if size >= factor:
            return f"{size / factor:.2f} {unit}".replace(".", ",")
    return f"{size} byte"


def project_id_from(env: Mapping[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    value = env.get(PROJECT_ENV_VAR, "").strip()
    if not value:
        raise BigQueryError(MISSING_PROJECT_MESSAGE)
    return value


def redact(text: str, project_id: str | None = None) -> str:
    """Remove the project ID, e-mail addresses, tokens and links from a message."""
    if project_id:
        text = re.sub(re.escape(project_id), "<project>", text, flags=re.IGNORECASE)
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _check_max_bytes(max_bytes: object) -> None:
    # bool is a subclass of int: True would silently mean a cap of one byte.
    if type(max_bytes) is not int or max_bytes <= 0:
        raise BigQueryError("Trần dung lượng phải là số nguyên dương (đơn vị byte).")
    if max_bytes > MAX_BYTES_CEILING:
        raise BigQueryError(
            f"Trần {format_bytes(max_bytes)} lớn hơn mức tối đa cho phép "
            f"{format_bytes(MAX_BYTES_CEILING)}."
        )


class BigQuery:
    """A connection that can only run capped queries. Create it with `connect`."""

    def __init__(self, client: Any, project_id: str, echo: Callable[[str], None] = print):
        self.__client = client  # name-mangled: callers must use run_query
        self.__project_id = project_id
        self.__echo = echo

    def run_query(
        self,
        sql: str,
        *,
        params: Sequence[Any] = (),
        max_bytes: int = DEFAULT_MAX_BYTES,
        dry_run_only: bool = False,
    ) -> QueryResult:
        """Estimate a query, then run it under a byte cap.

        `params` are `bigquery.ScalarQueryParameter` or `ArrayQueryParameter`
        objects, referred to as `@name` in the SQL. An estimate above `max_bytes`
        raises `BigQueryError` before anything is run. All rows are loaded into
        memory, so queries are expected to return aggregates.
        """
        _check_max_bytes(max_bytes)
        with _safe_errors(self.__project_id):
            from google.cloud import bigquery

            retry = bigquery.DEFAULT_RETRY.with_timeout(RETRY_TIMEOUT_SECONDS)
            # job_retry=None: a failed query is never submitted a second time.
            options = {
                "location": LOCATION,
                "retry": retry,
                "timeout": REQUEST_TIMEOUT_SECONDS,
                "job_retry": None,
            }
            dry_config = bigquery.QueryJobConfig(
                dry_run=True, use_query_cache=False, query_parameters=list(params)
            )
            estimate = self.__client.query(
                sql, job_config=dry_config, **options
            ).total_bytes_processed
            if estimate is None:
                raise BigQueryError("BigQuery không trả về dung lượng ước lượng nên đã dừng.")
            self.__echo(
                f"Dung lượng sẽ quét: {format_bytes(estimate)} (trần {format_bytes(max_bytes)})."
            )
            if estimate > max_bytes:
                raise BigQueryError(
                    f"Truy vấn cần quét {format_bytes(estimate)}, vượt trần "
                    f"{format_bytes(max_bytes)}. Chưa chạy. Hãy chọn ít cột hơn "
                    "hoặc thu hẹp _table_suffix."
                )
            if dry_run_only:
                return QueryResult(estimate, max_bytes, None, None)

            config = bigquery.QueryJobConfig(
                maximum_bytes_billed=max_bytes,
                job_timeout_ms=JOB_TIMEOUT_SECONDS * 1000,
                query_parameters=list(params),
            )
            job = self.__client.query(sql, job_config=config, **options)
            try:
                result = job.result(timeout=JOB_TIMEOUT_SECONDS, retry=retry, job_retry=None)
                rows = tuple(dict(row.items()) for row in result)
            except TimeoutError:
                # Best effort: job_timeout_ms stops the job on the server anyway.
                with contextlib.suppress(Exception):
                    job.cancel(timeout=REQUEST_TIMEOUT_SECONDS)
                raise
            return QueryResult(estimate, max_bytes, job.total_bytes_billed, rows)


def connect(
    env: Mapping[str, str] | None = None,
    *,
    interactive: bool = False,
    echo: Callable[[str], None] = print,
) -> BigQuery:
    """Return a connection for the project in `GCP_PROJECT_ID`.

    Only `interactive=True` (the `login` command) may open a browser. Otherwise
    the saved sign-in is used, and its absence is an error.
    """
    project_id = project_id_from(env)  # checked first: no sign-in without it
    with _safe_errors(project_id):
        from google.cloud import bigquery

        credentials = _sign_in() if interactive else _saved_credentials()
        client = bigquery.Client(project=project_id, credentials=credentials, location=LOCATION)
    return BigQuery(client, project_id, echo)


def login(env: Mapping[str, str] | None = None) -> int:
    """Sign in, run a free test query and return the exit code."""
    try:
        connection = connect(env, interactive=True)
        connection.run_query("select 1 as ok")
    except BigQueryError as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Đã hủy đăng nhập.", file=sys.stderr)
        return 1
    print("Đăng nhập thành công. Truy vấn thử chạy được.")
    return 0


def _sign_in() -> Any:
    import pydata_google_auth
    from pydata_google_auth import cache

    # REAUTH always asks again, so a wrong account can be replaced by signing in.
    return pydata_google_auth.get_user_credentials(list(SCOPES), credentials_cache=cache.REAUTH)


def _saved_credentials() -> Any:
    from pydata_google_auth import cache

    # Reading the cache directly never starts the browser flow.
    credentials = cache.READ_WRITE.load()
    if credentials is None or not credentials.has_scopes(list(SCOPES)):
        raise BigQueryError(NOT_SIGNED_IN_MESSAGE)
    return credentials


@contextlib.contextmanager
def _safe_errors(project_id: str):
    """Turn any failure into a `BigQueryError`, without the original traceback."""
    try:
        yield
    except BigQueryError:
        raise
    except ImportError:
        raise BigQueryError(MISSING_LIBRARY_MESSAGE) from None
    except Exception as error:
        raise BigQueryError(_describe(error, project_id)) from None


def _describe(error: Exception, project_id: str) -> str:
    import requests
    from google.api_core import exceptions as api
    from google.auth import exceptions as auth
    from pydata_google_auth import exceptions as pydata

    text = getattr(error, "message", None) or str(error)
    reasons = {
        item.get("reason")
        for item in getattr(error, "errors", None) or ()
        if isinstance(item, Mapping)
    }
    lowered = text.lower()

    if isinstance(error, pydata.PyDataConnectionError):
        return PORT_MESSAGE
    if isinstance(error, (pydata.PyDataCredentialsError, auth.RefreshError, api.Unauthorized)):
        return NOT_SIGNED_IN_MESSAGE
    # requests' ConnectTimeout is both a ConnectionError and a Timeout.
    if isinstance(error, (auth.TransportError, requests.ConnectionError, ConnectionError)):
        return NETWORK_MESSAGE
    if isinstance(error, (TimeoutError, requests.Timeout)):
        return TIMEOUT_MESSAGE
    if isinstance(error, api.RetryError):
        return NETWORK_MESSAGE
    if "bytesBilledLimitExceeded" in reasons or "limit for bytes billed" in lowered:
        return CAP_MESSAGE
    if "quotaExceeded" in reasons or "quota exceeded" in lowered:
        return QUOTA_MESSAGE
    if isinstance(error, api.TooManyRequests):
        return QUOTA_MESSAGE
    if "accessNotConfigured" in reasons or (
        "bigquery api" in lowered and ("has not been used" in lowered or "disabled" in lowered)
    ):
        return API_DISABLED_MESSAGE
    if isinstance(error, api.Forbidden):
        return NO_PERMISSION_MESSAGE
    if isinstance(error, api.NotFound):
        return NOT_FOUND_MESSAGE
    if isinstance(error, api.ServerError):
        return SERVER_MESSAGE
    # The first line holds the reason; later lines repeat the job and project.
    detail = redact(text, project_id).strip().split("\n")[0][:300]
    if isinstance(error, api.BadRequest):
        return f"BigQuery từ chối truy vấn: {detail}"
    return f"Lỗi không xác định ({type(error).__name__}): {detail}"
