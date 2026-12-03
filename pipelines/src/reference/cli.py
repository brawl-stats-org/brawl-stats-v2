"""`uv run reference <command>`: the single entry point. Nothing imports this module."""

import argparse

from common.cli import pipeline_flags, run_pipeline
from common.pipeline_monitor import PipelineMonitor
from reference.core.dump import Dump


def cmd_fetch(args: argparse.Namespace, monitor: PipelineMonitor) -> dict[str, str | int]:
    from reference.fetch.run import run

    return run(full=args.full)


def cmd_derive(args: argparse.Namespace, monitor: PipelineMonitor) -> dict[str, str | int]:
    from reference.derive.pipeline import DEFAULT_LOCALES, run

    return run(args.locales or DEFAULT_LOCALES)


def cmd_upload(args: argparse.Namespace, monitor: PipelineMonitor) -> dict[str, str | int]:
    from reference import upload

    if not args.execute:
        print("[DRY-RUN MODE] Use --execute to actually upload\n")
    return upload.run(dry_run=not args.execute, verbose=args.verbose, monitor=monitor)


def cmd_review(args: argparse.Namespace) -> None:
    from reference.core import log
    from reference.tools import review

    log.header("check" if args.check else "review", args.brawler or "all brawlers")
    if args.check:
        review.check()
    else:
        review.generate(args.brawler, args.positional)


def cmd_trace(args: argparse.Namespace) -> None:
    from reference.tools.trace import trace

    trace(args.desc_tid, args.token)


def cmd_coverage(args: argparse.Namespace) -> None:
    from reference.tools.coverage import report

    report()


def cmd_check_texts(args: argparse.Namespace) -> None:
    from reference.tools import check_texts

    for locale in args.locales or check_texts.generated_locales():
        check_texts.audit(locale)


def cmd_literals(args: argparse.Namespace) -> None:
    from reference.tools import literals

    if args.action == "list":
        literals.list_entries()
    elif args.action == "check":
        literals.check()
    elif args.action == "set":
        literals.set_value(args.card, args.token, args.number, args.why)
    else:
        literals.scale(args.card, args.token, args.number, args.why)


def cmd_history(args: argparse.Namespace) -> None:
    from pathlib import Path

    from reference.core import log, paths
    from reference.fetch.history import checkout

    log.header("history checkout", args.run_name)
    count = checkout(paths.HISTORY, args.run_name, Path(args.out))
    log.done(f"{count} files written to {args.out}")


def parser() -> argparse.ArgumentParser:
    locales = Dump().locales()
    root = argparse.ArgumentParser(
        prog="reference", description="Reference data pipeline (BrawlAPI dump) and its tools."
    )
    root.set_defaults(pipeline=False)
    commands = root.add_subparsers(dest="command", required=True)
    flags = pipeline_flags()
    flags.set_defaults(pipeline=True)

    fetch = commands.add_parser(
        "fetch", parents=[flags], help="download the BrawlAPI dump into data/raw/brawlify/"
    )
    fetch.add_argument("--full", action="store_true", help="ignore stored ETags")
    fetch.set_defaults(run=cmd_fetch)

    derive = commands.add_parser(
        "derive",
        parents=[flags],
        help="build data/reference/ and data/build/brawlify/ from data/raw/brawlify/",
    )
    derive.add_argument(
        "locales", nargs="*", choices=locales, metavar="LOCALE", help="default: fr en"
    )
    derive.set_defaults(run=cmd_derive)

    upload = commands.add_parser(
        "upload",
        parents=[flags],
        help="send data/reference/ and new dump archives to remote storage (dry run by default)",
    )
    upload.add_argument("--execute", action="store_true", help="actually upload")
    upload.add_argument("-v", "--verbose", action="store_true", help="verbose output")
    upload.set_defaults(run=cmd_upload)

    review = commands.add_parser(
        "review", help="write pipelines/inputs/reference/review/<brawler>.txt, or --check them"
    )
    review.add_argument("brawler", nargs="?", default="", help="only brawlers matching this")
    review.add_argument("--positional", action="store_true", help="only <VALUEn> slots")
    review.add_argument("--check", action="store_true", help="compare answers to the pipeline")
    review.set_defaults(run=cmd_review)

    trace = commands.add_parser("trace", help="replay one token segment by segment")
    trace.add_argument("desc_tid")
    trace.add_argument("token", help="a path without the <! > wrapper, or VALUE1")
    trace.set_defaults(run=cmd_trace)

    coverage = commands.add_parser("coverage", help="token coverage over the whole corpus")
    coverage.set_defaults(run=cmd_coverage)

    check_texts = commands.add_parser("check-texts", help="count raw tokens left in served texts")
    check_texts.add_argument("locales", nargs="*", choices=locales, metavar="LOCALE")
    check_texts.set_defaults(run=cmd_check_texts)

    literals = commands.add_parser("literals", help="manage literals.json")
    actions = literals.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    actions.add_parser("check")
    for action, number in (("set", "value"), ("scale", "factor")):
        sub = actions.add_parser(action)
        sub.add_argument("card")
        sub.add_argument("token")
        sub.add_argument("number", type=float, metavar=number)
        sub.add_argument("--why")
    literals.set_defaults(run=cmd_literals)

    history = commands.add_parser("history", help="past dump versions archived by fetch")
    history_actions = history.add_subparsers(dest="action", required=True)
    history_checkout = history_actions.add_parser(
        "checkout", help="rebuild the dump as of one run of data/raw/brawlify/history/"
    )
    history_checkout.add_argument(
        "run_name", metavar="RUN", help="a run name from history/index.json"
    )
    history_checkout.add_argument("out", metavar="OUT", help="directory to write the dump into")
    history.set_defaults(run=cmd_history)
    return root


def main() -> int:
    args = parser().parse_args()
    if args.pipeline:
        return run_pipeline(
            f"reference {args.command}",
            lambda monitor: args.run(args, monitor),
            notify_errors=args.notify_errors,
            notify_success=args.notify_success,
        )
    args.run(args)
    return 0
