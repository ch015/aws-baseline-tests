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


def _cmd_fixtures_plan(args: argparse.Namespace) -> int:
    from .iac import plan_all

    lock = plan_all(only=args.only)
    print(f"plans.lock.json: {len(lock['fixtures'])} fixtures")
    return 0


def _cmd_fixtures_verify(args: argparse.Namespace) -> int:
    from .iac import verify_plans

    problems = verify_plans()
    for line in problems:
        print(line)
    print("fixtures ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


def _cmd_run(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .run import run_experiment

    extra = ["b1-checkov-narrow", "b1-checkov-broad"] if args.with_checkov else []
    try:
        outdir = run_experiment(Path(args.experiment), extra_tools=extra,
                                allow_fixture_problems=args.allow_fixture_problems)
    except RuntimeError as exc:
        print(f"abt run: {exc}", file=sys.stderr)
        return 2
    print((outdir / "report.md").read_text())
    print(f"results: {outdir}")
    return 0


def _cmd_runtime_run(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .runtime import run_runtime

    try:
        outdir = run_runtime(Path(args.experiment), backends=args.backend or None, only=args.only or None)
    except (RuntimeError, TimeoutError) as exc:
        print(f"abt runtime run: {exc}", file=sys.stderr)
        return 2
    print((outdir / "report.md").read_text())
    print((outdir / "timing.md").read_text())
    print(f"results: {outdir}")
    import json

    manifest = outdir / "manifest.json"
    left = json.loads(manifest.read_text()).get("containers_not_removed", {}) if manifest.exists() else {}
    for bid, items in left.items():
        for c in items:
            print(f"abt runtime run: container not removed ({bid}): {c['name']}: {c['error']}", file=sys.stderr)
    incomplete = json.loads((outdir / "scores.json").read_text()).get("runtime", {}).get("incomplete", {})
    if incomplete:
        n = sum(len(v) for v in incomplete.values())
        print(f"abt runtime run: incomplete: {n} fixture run(s) did not finish "
              f"({', '.join(sorted(incomplete))}); see report.md", file=sys.stderr)
        return 2
    return 0


def _cmd_runtime_prepare(args: argparse.Namespace) -> int:
    from .deploy import prepare_provider
    from .tools import find_tool

    tofu = find_tool("tofu")
    if tofu is None:
        print("abt runtime prepare: run `abt tools fetch --with-tofu` first", file=sys.stderr)
        return 2
    print(f"provider cache: {prepare_provider(tofu)} (hashes checked against the lock file)")
    if args.with_docker:
        from .backends import FlociDocker, MotoDocker

        for b in (MotoDocker(), FlociDocker()):
            b.pull()
            print(f"pulled {b.image_ref} (content digest verified by docker)")
    return 0


def _cmd_runtime_form(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .adjudication import write_form

    path = write_form(Path(args.results))
    print(f"adjudication form: {path} (every decision column is empty; a person fills it in)")
    return 0


def _cmd_check_cis_text(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .ngram import find_overlaps, reference_texts, repo_files
    from .paths import ROOT

    ref = Path(args.reference)
    if args.fetch_prowler_reference:
        from .catalog import PROWLER_SHA256, PROWLER_URL
        from .ngram import fetch_prowler_reference
        from .paths import WORK_DIR

        ref = fetch_prowler_reference(WORK_DIR / "cis-reference" / "cis_7.0_aws.json",
                                      url=PROWLER_URL, sha256=PROWLER_SHA256)
        print(f"reference: {ref} (pinned Prowler 5.53.0 mapping, sha256 verified, not committed)")
    if not ref.exists():
        print(f"skipped: no CIS reference at {ref} (it is local-only and never committed)")
        return 0
    targets = {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8", errors="ignore")
               for p in repo_files(ROOT)}
    hits = find_overlaps(reference_texts(ref), targets, n=args.n)
    for name, gram in hits:
        print(f"{name}: '{gram}'")
    print(f"checked {len(targets)} files against {ref}: {len(hits)} overlap(s) of {args.n}+ words")
    return 1 if hits else 0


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

    fixtures = sub.add_parser("fixtures", help="G1/G2 fixtures")
    fixtures_sub = fixtures.add_subparsers(dest="fixtures_command", required=True)
    plan = fixtures_sub.add_parser(
        "plan", help="(network on first run) regenerate plan.json with the pinned OpenTofu and provider"
    )
    plan.add_argument("--only", help="fixture id prefix, e.g. s3/ or rds/baseline")
    plan.set_defaults(func=_cmd_fixtures_plan)
    fixtures_sub.add_parser(
        "verify", help="(offline) check committed plan.json files against their inputs"
    ).set_defaults(func=_cmd_fixtures_verify)

    run = sub.add_parser("run", help="evaluate fixtures and write results/<run_id>/")
    run.add_argument("experiment", help="experiment file, e.g. experiments/v0.1-static.yaml")
    run.add_argument("--with-checkov", action="store_true",
                     help="also run the B1 Checkov baseline (needs `uv sync --extra checkov`)")
    run.add_argument("--allow-fixture-problems", action="store_true",
                     help="report fixture review problems and continue instead of stopping")
    run.set_defaults(func=_cmd_run)

    runtime = sub.add_parser("runtime", help="v0.2 emulator runtime (loopback only)")
    runtime_sub = runtime.add_subparsers(dest="runtime_command", required=True)
    rrun = runtime_sub.add_parser("run", help="apply fixtures to emulators, check at runtime, compare")
    rrun.add_argument("experiment", help="experiment file, e.g. experiments/v0.2-runtime.yaml")
    rrun.add_argument("--backend", action="append", help="backend id (repeatable); default: the experiment's list")
    rrun.add_argument("--only", action="append", help="fixture id prefix (repeatable), e.g. s3/")
    rrun.set_defaults(func=_cmd_runtime_run)
    prep = runtime_sub.add_parser(
        "prepare", help="(network) cache the pinned AWS provider; --with-docker also pulls the Moto and Floci images by digest")
    prep.add_argument("--with-docker", action="store_true")
    prep.set_defaults(func=_cmd_runtime_prepare)
    form = runtime_sub.add_parser("adjudication-form", help="write a blank review form for a run's deviations")
    form.add_argument("results", help="results/<run_id> directory of a runtime run")
    form.set_defaults(func=_cmd_runtime_form)

    cis = sub.add_parser("check-cis-text", help="fail if repository text repeats CIS reference text")
    cis.add_argument("--reference", default="cis-reference",
                     help="local CIS reference file or directory (default: cis-reference/)")
    cis.add_argument("--n", type=int, default=12, help="consecutive words that count as a match")
    cis.add_argument("--fetch-prowler-reference", action="store_true",
                     help="(network) use the CIS text fields of the pinned Prowler 5.53.0 mapping as reference")
    cis.set_defaults(func=_cmd_check_cis_text)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
