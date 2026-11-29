"""Command line entry point: `abt <command>`."""

from __future__ import annotations

import argparse
import sys

from . import __version__


def _cmd_tools_fetch(args: argparse.Namespace) -> int:
    from .tools import fetch

    names = ["opa"] + (["tofu"] if args.with_tofu else [])
    for name in names:
        path = fetch(name)
        print(f"{name}: {path} (sha256 verified)")
    return 0


def _cmd_catalog_validate(args: argparse.Namespace) -> int:
    from .catalog import load_catalog

    cat = load_catalog()
    classified = sum(1 for q in cat.ids() if cat[q]["class"])
    print(f"catalog ok: {len(cat.ids())} items, {classified} with a draft class, "
          f"{len(cat.implemented_static())} with a static policy")
    return 0


def _cmd_catalog_crosscheck(args: argparse.Namespace) -> int:
    from .catalog import crosscheck, load_catalog

    problems = crosscheck(load_catalog())
    for line in problems:
        print(line)
    print("crosscheck ok" if not problems else f"{len(problems)} difference(s)")
    return 1 if problems else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="abt", description=__doc__)
    parser.add_argument("--version", action="version", version=f"abt {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    tools = sub.add_parser("tools", help="manage pinned external binaries")
    tools_sub = tools.add_subparsers(dest="tools_command", required=True)
    fetch = tools_sub.add_parser("fetch", help="download OPA (and optionally OpenTofu), verify SHA-256")
    fetch.add_argument("--with-tofu", action="store_true", help="also fetch OpenTofu (fixture regeneration)")
    fetch.set_defaults(func=_cmd_tools_fetch)

    catalog = sub.add_parser("catalog", help="G0 catalog")
    catalog_sub = catalog.add_subparsers(dest="catalog_command", required=True)
    catalog_sub.add_parser("validate", help="validate every entry against the schema").set_defaults(
        func=_cmd_catalog_validate
    )
    catalog_sub.add_parser(
        "crosscheck", help="(network) compare ids/flags with the pinned Prowler 5.53.0 mapping"
    ).set_defaults(func=_cmd_catalog_crosscheck)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
