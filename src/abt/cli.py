"""Command line entry point: `abt <command>`."""

from __future__ import annotations

import argparse
import sys

from . import __version__


class UsageError(RuntimeError):
    """A command line value abt cannot use; main() prints it and exits 2."""


def _cmd_tools_fetch(args: argparse.Namespace) -> int:
    from .tools import fetch

    names = ["opa"] + (["tofu"] if args.with_tofu else [])
    for name in names:
        path = fetch(name)
        print(f"{name}: {path} (sha256 verified)")
    return 0


def _size(path) -> int:
    import os

    total = 0
    for dirpath, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(dirpath, f)).st_size
            except OSError:
                pass
    return total


def _mb(n: int) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB"


def _cmd_cache_info(args: argparse.Namespace) -> int:
    from . import paths

    scan, tools = paths.WORK_DIR / "scan", paths.TOOLS_DIR
    print(f"scan work and provider cache: {scan} ({_mb(_size(scan))}); remove with `abt cache clean`")
    print(f"fetched tools (OPA, OpenTofu): {tools} ({_mb(_size(tools))}); `abt cache clean --tools` also removes "
          "them (`abt tools fetch` gets them again)")
    return 0


def _cmd_cache_clean(args: argparse.Namespace) -> int:
    import shutil

    from . import paths

    targets = [paths.WORK_DIR / "scan"] + ([paths.TOOLS_DIR] if args.tools else [])
    for t in targets:
        if t.exists():
            n = _size(t)
            shutil.rmtree(t)
            print(f"removed {t} ({_mb(n)})")
        else:
            print(f"nothing at {t}")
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


def _research(what: str) -> int | None:
    """Research commands need the clone (fixtures, experiments). Returns an exit code to
    stop with, or None to go on."""
    from .paths import need_repo

    try:
        need_repo(what)
    except RuntimeError as exc:
        print(f"{what}: {exc}", file=sys.stderr)
        return 2
    return None


def _cmd_fixtures_plan(args: argparse.Namespace) -> int:
    if (stop := _research("abt fixtures plan")) is not None:
        return stop
    from .iac import plan_all

    lock = plan_all(only=args.only)
    print(f"plans.lock.json: {len(lock['fixtures'])} fixtures")
    return 0


def _cmd_fixtures_verify(args: argparse.Namespace) -> int:
    if (stop := _research("abt fixtures verify")) is not None:
        return stop
    from .iac import verify_plans

    problems = verify_plans()
    for line in problems:
        print(line)
    print("fixtures ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


def _cmd_run(args: argparse.Namespace) -> int:
    if (stop := _research("abt run")) is not None:
        return stop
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
    if (stop := _research("abt runtime run")) is not None:
        return stop
    from pathlib import Path

    from .runtime import run_runtime

    try:
        outdir = run_runtime(Path(args.experiment), backends=args.backend or None, only=args.only or None,
                             resume=args.resume, time_cap=args.time_cap)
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


# ------------------------------------------------------------------ scan (v0.3)

def _formats(value: str) -> list[str]:
    from .scan_output import WRITERS

    fmts = [f.strip() for f in value.split(",") if f.strip()]
    bad = [f for f in fmts if f not in WRITERS]
    if bad:
        raise argparse.ArgumentTypeError(f"unknown format {', '.join(bad)}; choose from {', '.join(WRITERS)}")
    return fmts


def _items(value: str | None, mode: str) -> list[str] | None:
    if not value:
        return None
    from .scan import scan_items

    known = scan_items(mode)
    items = [q.strip() for q in value.split(",") if q.strip()]
    bad = [q for q in items if q not in known]
    if bad:
        raise UsageError(f"--only {', '.join(bad)}: not a {mode} check; see `abt scan list-checks`")
    return items


def _emit(report, args) -> int:
    from pathlib import Path

    from .scan_output import WRITERS, write_all

    if args.out:
        for p in write_all(report, Path(args.out), args.format):
            print(f"wrote {p}", file=sys.stderr)
    if args.stdout != "none":
        sys.stdout.write(WRITERS[args.stdout][1](report))
    code = report.exit_code()
    s = report.summary()
    if getattr(args, "fail_on_empty", False) and report.stats.get("resources_in_plan") == 0:
        code = 2
    print(f"abt scan {report.mode}: {s['fail']} fail, {s['error']} error, {s['undetermined']} undetermined, "
          f"{s['pass']} pass, {s['na']} n/a -> exit {code}", file=sys.stderr)
    return code


def sarif_prefix(source_dir, root, *, cwd=None) -> str:
    """The scanned directory relative to the SARIF root: `root` if given, else the nearest
    enclosing git work tree, else the current directory. GitHub code scanning resolves
    SARIF paths against the repository root."""
    import os
    from pathlib import Path

    source_dir = Path(source_dir).resolve()
    if root is None:
        root = next((d for d in [source_dir, *source_dir.parents] if (d / ".git").exists()), None)
    base = Path(root).resolve() if root is not None else Path(cwd or os.getcwd()).resolve()
    rel = os.path.relpath(source_dir, base)
    return "" if rel == "." else Path(rel).as_posix()


def _cmd_scan_iac(args: argparse.Namespace) -> int:
    from pathlib import Path

    from .scan import ScanInputError, load_plan_file, scan_plan

    path = Path(args.path).expanduser()
    items = _items(args.only, "iac")
    notes: list[str] = []
    source_dir = None
    try:
        if path.is_dir():
            from .iacplan import PlanError, plan_directory
            from .paths import WORK_DIR
            from .tools import find_tool

            tofu = Path(args.tofu) if args.tofu else find_tool("tofu")
            if tofu is None:
                print("abt scan iac: planning a directory needs OpenTofu: run `abt tools fetch --with-tofu` once, "
                      "or pass --tofu /path/to/tofu (or terraform), or give a plan JSON file", file=sys.stderr)
                return 2
            try:
                run = plan_directory(path, tofu, var_files=args.var_file or [], variables=args.var or [],
                                     work_root=WORK_DIR / "scan", keep=args.keep_work,
                                     log=lambda m: print(m, file=sys.stderr), trust_code=args.trust_code)
            except PlanError as exc:
                print(f"abt scan iac: {exc}", file=sys.stderr)
                return 2
            plan, kind = run.plan, "directory"
            source_dir = path.resolve()
            notes.append(f"Planned with {tofu.name} {run.tofu_version} against a throwaway local Moto server "
                         f"in {run.seconds:.0f}s; values that only the real account knows are unknown here.")
            if args.trust_code:
                notes.append("--trust-code: abt did not check the code for programs, storage module sources "
                             "or providers outside its short list before planning.")
            if run.egress_refused:
                notes.append(f"The egress gate refused {len(run.egress_refused)} request(s) that tried to leave "
                             "127.0.0.1 during plan; data sources that needed them may be incomplete.")
        else:
            plan, kind = load_plan_file(path, max_bytes=args.max_input_mb * 2**20)
            if kind == "state":
                notes.append("State JSON: resources as they exist, without configuration. Links that "
                             "depend on configuration references are judged from values only.")
    except ScanInputError as exc:
        print(f"abt scan iac: {exc}", file=sys.stderr)
        return 2
    report = scan_plan(plan, target={"kind": kind, "path": str(path)}, items=items, source_dir=source_dir,
                       notes=notes)
    if source_dir is not None:
        report.source_prefix = sarif_prefix(source_dir, Path(args.sarif_root) if args.sarif_root else None)
    if report.stats.get("resources_in_plan") == 0:
        msg = ("the plan has no resources, so nothing was checked (an empty configuration, or the plan "
               "was made from the wrong directory)")
        report.notes.append(msg[0].upper() + msg[1:] + ".")
        print(f"abt scan iac: warning: {msg}" + ("; --fail-on-empty: exit 2" if args.fail_on_empty else ""),
              file=sys.stderr)
    return _emit(report, args)


def _confirm(prompt: str) -> bool:
    try:
        return input(prompt).strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _cmd_scan_account(args: argparse.Namespace) -> int:
    import json

    from .readonly import ReadOnlySession, iam_policy

    if args.print_iam_policy:
        print(json.dumps(iam_policy(), indent=2))
        return 0
    items = _items(args.only, "account")
    from botocore.exceptions import BotoCoreError, ClientError

    from .guard import GuardError

    try:
        session = ReadOnlySession(profile=args.profile, endpoint_url=args.endpoint_url,
                                  default_region=(args.region or [None])[0])
        regions = args.region or ([session.default_region] if session.default_region else [])
        if args.all_regions:
            ec2 = session.client("ec2", regions[0] if regions else "us-east-1")
            regions = sorted(r["RegionName"] for r in ec2.describe_regions()["Regions"])
        if not regions:
            print("abt scan account: no region: pass --region (repeatable) or set one in the profile",
                  file=sys.stderr)
            return 2
        ident = session.identity()
    except (GuardError, ClientError, BotoCoreError) as exc:
        print(f"abt scan account: cannot start: {exc}", file=sys.stderr)
        return 2
    where = f" through {session.endpoint_url} (local emulator)" if session.endpoint_url else ""
    print(f"Account:   {ident['account']}\nPrincipal: {ident['arn']}\nRegions:   {', '.join(regions)}{where}\n"
          "abt calls read-only APIs only (allow list: abt/readonly.py); write calls are refused in code.",
          file=sys.stderr)
    if not args.yes:
        if not sys.stdin.isatty():
            print("abt scan account: not a terminal; check the account above and pass --yes", file=sys.stderr)
            return 2
        if not _confirm("Scan this account? [y/N] "):
            print("abt scan account: cancelled", file=sys.stderr)
            return 2
    from .scan import scan_account

    report = scan_account(session, regions, items=items, log=lambda m: print(m, file=sys.stderr))
    return _emit(report, args)


def _cmd_scan_list(args: argparse.Namespace) -> int:
    from .catalog import load_catalog

    cat = load_catalog()
    print("| CIS | level | iac | account | check |\n|---|---|---|---|---|")
    for q in cat.ids():
        sc = cat[q].get("scan") or {}
        if sc.get("iac") or sc.get("account"):
            print(f"| {q} | {cat[q]['profile']} | {'yes' if sc.get('iac') else '-'} | "
                  f"{'yes' if sc.get('account') else '-'} | {cat[q].get('title', '')} |")
    return 0


def _cmd_verify_account(args: argparse.Namespace) -> int:
    if (stop := _research("abt verify account")) is not None:
        return stop
    from .tools import find_tool
    from .verify import verify_account

    tofu = find_tool("tofu")
    if tofu is None:
        print("abt verify account: run `abt tools fetch --with-tofu` and `abt runtime prepare` first", file=sys.stderr)
        return 2
    code = 0
    for bid in args.backend:
        s = verify_account(bid, tofu, log=lambda m: print(m, file=sys.stderr))
        print(f"{bid}: apply {'ok' if s['apply']['ok'] else 'FAILED'}, {s['match']}/{s['items']} items as expected"
              f" -> {s['out']}/comparison.md")
        for m in s["mismatch"]:
            print(f"  {m['cis_id']}: expected {m['expected']}, got {m['observed']} ({m['reason'][:120]})")
        if s["mismatch"] or not s["apply"]["ok"]:
            code = 1
    return code


def _add_output_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", metavar="DIR", help="write report.md, report.html, findings.json, findings.sarif here")
    p.add_argument("--format", type=_formats, default=["md", "html", "json", "sarif"], metavar="LIST",
                   help="files to write with --out, comma separated (default: md,html,json,sarif)")
    p.add_argument("--stdout", choices=["md", "json", "sarif", "html", "none"], default="md",
                   help="what to print on stdout (default: md)")
    p.add_argument("--only", metavar="IDS", help="comma separated CIS ids, e.g. 2.8,6.3")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="abt", description=__doc__)
    parser.add_argument("--version", action="version", version=f"abt {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="check your own Terraform/OpenTofu code or AWS account (v0.3)",
                          description="Exit codes: 0 nothing failed and every item was decided; "
                                      "1 at least one item failed; "
                                      "2 abt could not run (input, credentials, missing tool, crash); "
                                      "3 nothing failed but some items were not decided (error, or "
                                      "undetermined: a value known only after apply).")
    scan_sub = scan.add_subparsers(dest="scan_command", required=True)
    siac = scan_sub.add_parser(
        "iac", help="static check of a Terraform/OpenTofu directory, plan JSON or state JSON",
        description="PATH is a JSON file from `terraform show -json <planfile>` or `terraform show -json` "
                    "(state), or a directory with *.tf files. For a directory abt runs tofu init and tofu plan "
                    "on a throwaway copy: providers get fake credentials and a throwaway local Moto server, "
                    "and their AWS requests go through abt's egress gate. Planning runs the code with your "
                    "user's rights, so abt first refuses code that would run a program (data \"external\"), "
                    "download a module from a storage service (s3::, gcs::) or use a provider outside a short "
                    "hashicorp list; --trust-code skips that check. Only scan directories you would run "
                    "`terraform plan` on; for other code give a plan JSON. Exit codes as in `abt scan --help`.")
    siac.add_argument("path", help="directory with *.tf files, or a plan/state JSON file")
    siac.add_argument("--var-file", action="append", help="passed to tofu plan (repeatable)")
    siac.add_argument("--var", action="append", metavar="NAME=VALUE", help="passed to tofu plan (repeatable)")
    siac.add_argument("--tofu", help="OpenTofu or Terraform binary (default: the one `abt tools fetch --with-tofu` got)")
    siac.add_argument("--max-input-mb", type=int, default=1024, help="refuse JSON files larger than this (default 1024)")
    siac.add_argument("--keep-work", action="store_true", help="keep the throwaway copy and plan for debugging")
    siac.add_argument("--sarif-root", metavar="DIR",
                      help="directory SARIF paths are relative to (default: the git work tree that holds PATH, "
                           "else the current directory), so GitHub code scanning finds the files")
    siac.add_argument("--trust-code", action="store_true",
                      help="plan a directory even if it runs programs, downloads modules from storage services "
                           "or needs providers outside abt's short list (only for code you trust)")
    siac.add_argument("--fail-on-empty", action="store_true",
                      help="exit 2 when the plan has no resources at all (catches an empty plan step in CI)")
    _add_output_args(siac)
    siac.set_defaults(func=_cmd_scan_iac)
    sacc = scan_sub.add_parser(
        "account", help="read-only runtime check of an AWS account with your credentials",
        description="Uses your AWS credentials (profile, environment or SSO) and calls only the read-only "
                    "APIs on abt's allow list; any other call is refused before it is sent. Shows the account "
                    "id, principal and regions and asks before it starts (--yes to skip). "
                    "Least-privilege IAM policy: --print-iam-policy. Exit codes as in `abt scan --help`.")
    sacc.add_argument("--profile", help="AWS profile name (default: boto3's usual credential chain)")
    sacc.add_argument("--region", action="append", help="region to scan (repeatable; default: the profile's region)")
    sacc.add_argument("--all-regions", action="store_true", help="scan every region enabled for the account")
    sacc.add_argument("--yes", action="store_true", help="do not ask for confirmation (CI)")
    sacc.add_argument("--endpoint-url", help="test against a local emulator (http://127.0.0.1:<port> only; fake credentials)")
    sacc.add_argument("--print-iam-policy", action="store_true", help="print the least-privilege IAM policy and exit")
    _add_output_args(sacc)
    sacc.set_defaults(func=_cmd_scan_account)
    scan_sub.add_parser("list-checks", help="list the CIS items each scan mode checks").set_defaults(
        func=_cmd_scan_list)

    verify = sub.add_parser("verify", help="check abt itself end to end on local emulators (needs a clone)")
    verify_sub = verify.add_subparsers(dest="verify_command", required=True)
    vacc = verify_sub.add_parser(
        "account", help="apply examples/account-demo to a local emulator, scan it, compare with expected.yaml",
        description="Exit 0 when every item got its expected verdict, 1 otherwise. Docker backends need a "
                    "Docker daemon and `abt runtime prepare --with-docker`.")
    vacc.add_argument("--backend", action="append", required=True,
                      help="B-moto-pypi, B-moto-docker or C-floci-docker (repeatable)")
    vacc.set_defaults(func=_cmd_verify_account)

    cache = sub.add_parser("cache", help="show or remove abt's scan work files and provider cache")
    cache_sub = cache.add_subparsers(dest="cache_command", required=True)
    cache_sub.add_parser("info", help="where the caches are and how big").set_defaults(func=_cmd_cache_info)
    clean = cache_sub.add_parser(
        "clean", help="remove the scan work directory and its provider cache (about 0.7 GB per AWS provider "
                      "version); research state such as runtime checkpoints is kept")
    clean.add_argument("--tools", action="store_true", help="also remove the fetched OPA and OpenTofu binaries")
    clean.set_defaults(func=_cmd_cache_clean)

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
    rrun.add_argument("--resume", action="store_true",
                      help="reuse fixtures an interrupted run of the same run_id finished (.work/runtime-checkpoints/)")
    rrun.add_argument("--time-cap", type=float, metavar="SECONDS",
                      help="override the experiment's time_cap_seconds; 0 means no cap")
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


def _label(args: argparse.Namespace) -> str:
    sub = getattr(args, f"{args.command}_command", None)
    return " ".join(["abt", args.command] + ([sub] if sub else []))


def main(argv: list[str] | None = None) -> int:
    """Every failure to run ends in exit 2 with one line on stderr, never in a traceback and
    exit 1: 1 means "findings" to a CI step (README, GitHub Actions example)."""
    import os

    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print(f"{_label(args)}: interrupted", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - see docstring
        from .readonly import ReadOnlyViolation

        if os.environ.get("ABT_DEBUG"):
            import traceback

            traceback.print_exc()
        kind = "" if isinstance(exc, (UsageError, ReadOnlyViolation)) else f"{exc.__class__.__name__}: "
        text = str(exc) or exc.__class__.__name__
        if isinstance(exc, OSError) and exc.filename:
            text = f"{exc.filename}: {exc.strerror or text}"
        print(f"{_label(args)}: {kind}{text}" + ("" if os.environ.get("ABT_DEBUG") else
                                                  " (set ABT_DEBUG=1 for a traceback)"
                                                  if not isinstance(exc, UsageError) else ""), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
