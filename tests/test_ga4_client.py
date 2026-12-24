"""Tests for the BigQuery client. Everything that could reach Google is faked."""

import ast
import json
import sys
from pathlib import Path

import pytest
import requests
from google.api_core import exceptions as api
from google.auth import exceptions as auth
from google.auth.credentials import AnonymousCredentials
from google.cloud import bigquery
from pydata_google_auth import cache
from pydata_google_auth import exceptions as pydata

from explab import cli
from explab.ga4 import client as ga4

PROJECT = "secret-project-123456"
EMAIL = "someone@example.com"
TOKEN = "ya29.a0Af-not_a_real.token"
ENV = {ga4.PROJECT_ENV_VAR: PROJECT}
SRC = Path(ga4.__file__).resolve().parents[1]
# Saved before the autouse fixture replaces it.
RealClient = bigquery.Client


class FakeJob:
    def __init__(self, owner, config):
        self.owner = owner
        self.total_bytes_processed = owner.estimate
        self.total_bytes_billed = 0
        self.cancelled = False

    def result(self, **kwargs):
        self.owner.result_kwargs = kwargs
        if self.owner.result_error:
            raise self.owner.result_error
        return [{"ok": 1}]

    def cancel(self, **kwargs):
        self.cancelled = True


class FakeClient:
    def __init__(self, estimate=0, error=None, result_error=None):
        self.estimate = estimate
        self.error = error
        self.result_error = result_error
        self.calls = []
        self.jobs = []

    def query(self, sql, job_config, **kwargs):
        self.calls.append((sql, job_config, kwargs))
        if self.error:
            raise self.error
        self.jobs.append(FakeJob(self, job_config))
        return self.jobs[-1]

    @property
    def executed(self):
        return [config for _, config, _ in self.calls if not config.dry_run]


class FakeCredentials:
    def __init__(self, scopes=ga4.SCOPES):
        self.scopes = scopes

    def has_scopes(self, wanted):
        return set(wanted) <= set(self.scopes)


@pytest.fixture(autouse=True)
def no_real_google(monkeypatch):
    """Fail loudly if a test would sign in, read the token file or build a client."""

    def forbidden(*args, **kwargs):
        raise AssertionError("a test reached Google")

    monkeypatch.delenv(ga4.PROJECT_ENV_VAR, raising=False)
    monkeypatch.setattr("pydata_google_auth.get_user_credentials", forbidden)
    monkeypatch.setattr(cache.ReadWriteCredentialsCache, "load", forbidden)
    monkeypatch.setattr(bigquery, "Client", forbidden)


@pytest.fixture
def signed_in(monkeypatch):
    """Fake the sign-in and the client; return what they were called with."""
    seen = {"client": FakeClient()}

    def get_user_credentials(scopes, **kwargs):
        seen["sign_in"] = (scopes, kwargs)
        return FakeCredentials()

    def make_client(**kwargs):
        seen["client_kwargs"] = kwargs
        return seen["client"]

    monkeypatch.setattr("pydata_google_auth.get_user_credentials", get_user_credentials)
    monkeypatch.setattr(bigquery, "Client", make_client)
    return seen


def connection(fake):
    return ga4.BigQuery(fake, PROJECT)


def assert_no_secrets(text):
    for secret in (PROJECT, EMAIL, TOKEN):
        assert secret not in text


def test_every_executed_query_is_dry_run_first_and_capped(capsys):
    fake = FakeClient(estimate=3 * ga4.GIB)

    result = connection(fake).run_query("select x")

    (_, dry, _), (_, real, options) = fake.calls
    assert dry.dry_run is True and dry.use_query_cache is False
    assert real.maximum_bytes_billed == ga4.DEFAULT_MAX_BYTES == 5 * ga4.GIB
    assert options["location"] == "US"
    assert options["job_retry"] is None
    assert options["timeout"] == ga4.REQUEST_TIMEOUT_SECONDS
    assert fake.result_kwargs["timeout"] == ga4.JOB_TIMEOUT_SECONDS
    assert result.rows == ({"ok": 1},)
    assert result.estimated_bytes == 3 * ga4.GIB
    assert "3,00 GiB (trần 5,00 GiB)" in capsys.readouterr().out


class FakeHttp:
    """Stands in for the HTTP session under the real BigQuery library."""

    is_mtls = False

    def __init__(self):
        self.jobs = []

    def request(self, method, url, data=None, **kwargs):
        reference = {"projectId": PROJECT, "jobId": "job", "location": "US"}
        if method == "POST":
            body = json.loads(data)
            self.jobs.append(body["configuration"])
            payload = {
                "jobReference": body["jobReference"],
                "configuration": body["configuration"],
                "status": {"state": "DONE"},
                "statistics": {"query": {"totalBytesProcessed": "7", "totalBytesBilled": "0"}},
            }
        else:
            payload = {
                "jobReference": reference,
                "jobComplete": True,
                "totalRows": "1",
                "schema": {"fields": [{"name": "ok", "type": "INTEGER"}]},
                "rows": [{"f": [{"v": "1"}]}],
            }
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(payload).encode()
        return response


def test_the_real_library_puts_the_cap_in_the_request():
    http = FakeHttp()
    real = RealClient(project=PROJECT, credentials=AnonymousCredentials(), _http=http)

    result = connection(real).run_query("select 1 as ok")

    dry, executed = http.jobs
    assert dry["dryRun"] is True
    assert executed["query"]["maximumBytesBilled"] == str(ga4.DEFAULT_MAX_BYTES)
    assert executed["jobTimeoutMs"] == str(ga4.JOB_TIMEOUT_SECONDS * 1000)
    assert result.rows == ({"ok": 1},)
    assert result.estimated_bytes == 7


@pytest.mark.parametrize(
    "bad", [None, 0, -1, True, 1.5, float("inf"), "100", ga4.MAX_BYTES_CEILING + 1]
)
def test_invalid_cap_is_rejected_before_any_call(bad):
    fake = FakeClient()

    with pytest.raises(ga4.BigQueryError, match="[Tt]rần"):
        connection(fake).run_query("select x", max_bytes=bad)

    assert fake.calls == []


def test_the_largest_allowed_cap_is_accepted():
    fake = FakeClient()

    connection(fake).run_query("select x", max_bytes=ga4.MAX_BYTES_CEILING)

    assert fake.executed[0].maximum_bytes_billed == ga4.MAX_BYTES_CEILING


def test_estimate_above_the_cap_stops_before_running():
    fake = FakeClient(estimate=101)

    with pytest.raises(ga4.BigQueryError, match="vượt trần"):
        connection(fake).run_query("select x", max_bytes=100)

    assert len(fake.calls) == 1 and fake.executed == []


def test_missing_estimate_stops_before_running():
    fake = FakeClient(estimate=None)

    with pytest.raises(ga4.BigQueryError, match="ước lượng"):
        connection(fake).run_query("select x")

    assert fake.executed == []


def test_dry_run_only_never_executes():
    fake = FakeClient(estimate=10)

    result = connection(fake).run_query("select x", dry_run_only=True)

    assert fake.executed == []
    assert result.rows is None and result.estimated_bytes == 10


def test_parameters_are_sent_as_query_parameters_not_text():
    fake = FakeClient()
    param = bigquery.ScalarQueryParameter("first", "STRING", "20201101")

    connection(fake).run_query("select @first", params=[param])

    for sql, config, _ in fake.calls:
        assert sql == "select @first"
        assert config.query_parameters == [param]


def test_slow_query_is_cancelled():
    fake = FakeClient(result_error=TimeoutError())

    with pytest.raises(ga4.BigQueryError) as info:
        connection(fake).run_query("select x")

    assert str(info.value) == ga4.TIMEOUT_MESSAGE
    assert fake.jobs[-1].cancelled


@pytest.mark.parametrize(
    ("size", "text"),
    [(0, "0 byte"), (2048, "2,00 KiB"), (3 * 1024**2, "3,00 MiB"), (ga4.GIB, "1,00 GiB")],
)
def test_format_bytes(size, text):
    assert ga4.format_bytes(size) == text


LEAK = f"project {PROJECT} user {EMAIL} Bearer {TOKEN}"


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (api.Forbidden(f"Access Denied: {LEAK}"), ga4.NO_PERMISSION_MESSAGE),
        (
            api.Forbidden(f"BigQuery API has not been used in {LEAK} or it is disabled"),
            ga4.API_DISABLED_MESSAGE,
        ),
        (api.Forbidden(LEAK, errors=[{"reason": "quotaExceeded"}]), ga4.QUOTA_MESSAGE),
        (api.TooManyRequests(LEAK), ga4.QUOTA_MESSAGE),
        (api.BadRequest(LEAK, errors=[{"reason": "bytesBilledLimitExceeded"}]), ga4.CAP_MESSAGE),
        (api.NotFound(LEAK), ga4.NOT_FOUND_MESSAGE),
        (api.Unauthorized(LEAK), ga4.NOT_SIGNED_IN_MESSAGE),
        (api.ServiceUnavailable(LEAK), ga4.SERVER_MESSAGE),
        (auth.RefreshError(LEAK), ga4.NOT_SIGNED_IN_MESSAGE),
        (auth.TransportError(LEAK), ga4.NETWORK_MESSAGE),
        (requests.ConnectTimeout(LEAK), ga4.NETWORK_MESSAGE),
        (requests.ReadTimeout(LEAK), ga4.TIMEOUT_MESSAGE),
        (api.RetryError(LEAK, cause=None), ga4.NETWORK_MESSAGE),
        (pydata.PyDataCredentialsError(LEAK), ga4.NOT_SIGNED_IN_MESSAGE),
        (pydata.PyDataConnectionError(LEAK), ga4.PORT_MESSAGE),
    ],
)
def test_common_failures_become_short_vietnamese_messages(error, message):
    with pytest.raises(ga4.BigQueryError) as info:
        connection(FakeClient(error=error)).run_query("select x")

    assert str(info.value) == message
    assert info.value.__cause__ is None and info.value.__suppress_context__


@pytest.mark.parametrize(
    "error",
    [
        api.BadRequest(
            f"Syntax error near {PROJECT.upper()}.ds by {EMAIL} at "
            f"https://bigquery.googleapis.com/projects/{PROJECT}/jobs {TOKEN} "
            "projects/987654321012 1//refresh-token\nJob ID: abc"
        ),
        RuntimeError(f"boom {LEAK}"),
    ],
)
def test_google_detail_is_redacted(error):
    with pytest.raises(ga4.BigQueryError) as info:
        connection(FakeClient(error=error)).run_query("select x")

    text = str(info.value)
    assert_no_secrets(text)
    for secret in (PROJECT.upper(), "987654321012", "refresh-token", "https://", "Job ID"):
        assert secret not in text
    assert "<project>" in text


def test_connect_uses_the_saved_sign_in_and_never_the_browser(monkeypatch):
    seen = {}
    monkeypatch.setattr(cache.ReadWriteCredentialsCache, "load", lambda self: FakeCredentials())
    monkeypatch.setattr(bigquery, "Client", lambda **kwargs: seen.update(kwargs) or FakeClient())

    ga4.connect(ENV).run_query("select 1")

    assert seen["project"] == PROJECT
    assert seen["location"] == "US"


@pytest.mark.parametrize("saved", [None, FakeCredentials(scopes=("other",))])
def test_connect_without_a_usable_sign_in_says_to_log_in(monkeypatch, saved):
    monkeypatch.setattr(cache.ReadWriteCredentialsCache, "load", lambda self: saved)

    with pytest.raises(ga4.BigQueryError) as info:
        ga4.connect(ENV)

    assert str(info.value) == ga4.NOT_SIGNED_IN_MESSAGE


@pytest.mark.parametrize("env", [{}, {ga4.PROJECT_ENV_VAR: "  "}])
def test_missing_project_prints_setup_steps_without_signing_in(env, capsys):
    assert ga4.login(env) == 1

    err = capsys.readouterr().err
    assert err.strip() == ga4.MISSING_PROJECT_MESSAGE
    assert "explab ga4 login" in err


def test_login_command_signs_in_and_runs_a_free_query(signed_in, monkeypatch, capsys, caplog):
    monkeypatch.setenv(ga4.PROJECT_ENV_VAR, PROJECT)

    assert cli.main(["ga4", "login"]) == 0

    scopes, kwargs = signed_in["sign_in"]
    assert scopes == ["https://www.googleapis.com/auth/bigquery"]
    assert kwargs == {"credentials_cache": cache.REAUTH}
    assert [sql for sql, _, _ in signed_in["client"].calls] == ["select 1 as ok"] * 2
    assert signed_in["client"].executed[0].maximum_bytes_billed == ga4.DEFAULT_MAX_BYTES
    captured = capsys.readouterr()
    assert "Đăng nhập thành công" in captured.out
    assert_no_secrets(captured.out + captured.err + caplog.text)


def test_login_failure_has_exit_code_one_and_no_traceback(signed_in, capsys):
    signed_in["client"] = FakeClient(error=api.Forbidden(LEAK))

    assert ga4.login(ENV) == 1

    err = capsys.readouterr().err
    assert err.strip() == ga4.NO_PERMISSION_MESSAGE


def test_cancelled_login_is_reported(monkeypatch, capsys):
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr("pydata_google_auth.get_user_credentials", interrupted)

    assert ga4.login(ENV) == 1
    assert "hủy" in capsys.readouterr().err


def test_missing_library_is_explained(monkeypatch):
    monkeypatch.setitem(sys.modules, "pydata_google_auth", None)

    with pytest.raises(ga4.BigQueryError) as info:
        ga4.connect(ENV, interactive=True)

    assert str(info.value) == ga4.MISSING_LIBRARY_MESSAGE


def test_saved_token_lives_outside_the_repository():
    assert not Path(cache.READ_WRITE._path).resolve().is_relative_to(SRC.parents[1])


def calls_named(tree, names):
    """Yield (enclosing function, line) for every call of a method in `names`."""

    def walk(node, function):
        if isinstance(node, ast.FunctionDef):
            function = node.name
        if isinstance(node, ast.Call):
            target = node.func
            name = getattr(target, "attr", getattr(target, "id", None))
            if name in names:
                yield function, node.lineno
        for child in ast.iter_child_nodes(node):
            yield from walk(child, function)

    yield from walk(tree, None)


def test_only_run_query_submits_queries():
    """A static guard, not a proof.

    It reads `src/explab` only, and would miss `getattr(x, "query")`, an alias of
    the bound method, the REST API or `pandas.read_gbq` under another name. It
    also flags any other `.query()` method (DuckDB, pandas), on purpose.
    """
    query_sites, client_sites = [], []
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        name = path.relative_to(SRC).as_posix()
        query_names = {"query", "query_and_wait", "read_gbq"}
        query_sites += [(name, function) for function, _ in calls_named(tree, query_names)]
        client_sites += [(name, function) for function, _ in calls_named(tree, {"Client"})]

    assert query_sites == [("ga4/client.py", "run_query")] * 2
    assert client_sites == [("ga4/client.py", "connect")]
