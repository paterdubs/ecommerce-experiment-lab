"""Command line entry point: `explab <command>`.

To add a command, write a handler and put it in `HANDLERS` or `GA4_HANDLERS`.
Handlers import their modules inside the function body, so that `explab --help`
and the web app do not need the development dependencies.
"""

import argparse
import sys
from collections.abc import Callable, Mapping, Sequence

Handler = Callable[[argparse.Namespace], int]

EXIT_NOT_IMPLEMENTED = 3


def _ingest(args: argparse.Namespace) -> int:
    from explab import ingest

    return ingest.run()


def _build(args: argparse.Namespace) -> int:
    from explab import build

    return build.run()


def _check(args: argparse.Namespace) -> int:
    from explab import check

    return check.run()


def _analyze(args: argparse.Namespace) -> int:
    from explab import analyze

    return analyze.run()


def _export(args: argparse.Namespace) -> int:
    from explab import export

    return export.run()


def _ga4_login(args: argparse.Namespace) -> int:
    from explab.ga4 import client

    return client.login()


def _ga4_dry_run(args: argparse.Namespace) -> int:
    from explab.ga4 import check

    return check.dry_run()


def _ga4_extract(args: argparse.Namespace) -> int:
    from explab.ga4 import extract

    return extract.run()


def _ga4_check(args: argparse.Namespace) -> int:
    from explab.ga4 import check

    return check.run()


# `None` marks a command that has no implementation yet.
# The order of HANDLERS is the order in which `all` runs them.
HANDLERS: dict[str, Handler | None] = {
    "ingest": _ingest,
    "build": _build,
    "check": _check,
    "analyze": _analyze,
    "export": _export,
}
GA4_HANDLERS: dict[str, Handler | None] = {
    "login": _ga4_login,
    "dry-run": _ga4_dry_run,
    "extract": _ga4_extract,
    "check": _ga4_check,
}

HELP = {
    "ingest": "tải và kiểm tra dữ liệu gốc",
    "build": "dựng bảng làm việc từ dữ liệu gốc",
    "check": "đối chiếu dữ liệu với số kiểm soát",
    "analyze": "chạy các phân tích",
    "export": "xuất số tổng hợp để công bố",
}
GA4_HELP = {
    "login": "đăng nhập BigQuery",
    "dry-run": "ước lượng dung lượng quét, không chạy truy vấn",
    "extract": "trích số tổng hợp của phễu",
    "check": "đối chiếu số kiểm soát GA4 và đo các bẫy dữ liệu",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="explab", description="Phòng thí nghiệm A/B")
    commands = parser.add_subparsers(dest="command", required=True, metavar="<lệnh>")
    for name, text in HELP.items():
        commands.add_parser(name, help=text, description=text)
    all_help = f"chạy lần lượt {', '.join(HELP)}"
    commands.add_parser("all", help=all_help, description=all_help)

    ga4_help = "lệnh phễu GA4 (cần tài khoản đám mây)"
    ga4 = commands.add_parser("ga4", help=ga4_help, description=ga4_help)
    ga4_commands = ga4.add_subparsers(dest="ga4_command", required=True, metavar="<lệnh>")
    for name, text in GA4_HELP.items():
        ga4_commands.add_parser(name, help=text, description=text)
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    handlers: Mapping[str, Handler | None] | None = None,
    ga4_handlers: Mapping[str, Handler | None] | None = None,
) -> int:
    """Run one command and return its exit code."""
    _use_utf8_output()
    args = build_parser().parse_args(argv)
    handlers = HANDLERS if handlers is None else handlers
    ga4_handlers = GA4_HANDLERS if ga4_handlers is None else ga4_handlers

    if args.command == "ga4":
        name = args.ga4_command
        return _run(f"ga4 {name}", ga4_handlers.get(name), args)
    if args.command == "all":
        return _run_all(handlers, args)
    return _run(args.command, handlers.get(args.command), args)


def _run(label: str, handler: Handler | None, args: argparse.Namespace) -> int:
    if handler is None:
        print(f"Lệnh '{label}' chưa được cài đặt.", file=sys.stderr)
        return EXIT_NOT_IMPLEMENTED
    return handler(args)


def _run_all(handlers: Mapping[str, Handler | None], args: argparse.Namespace) -> int:
    for name in HANDLERS:
        code = _run(name, handlers.get(name), args)
        if code != 0:
            print(f"Dừng ở bước '{name}' (mã lỗi {code}).", file=sys.stderr)
            return code
    return 0


def _use_utf8_output() -> None:
    # Redirected output on Windows defaults to a legacy code page (e.g. cp1252)
    # that cannot encode Vietnamese.
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
