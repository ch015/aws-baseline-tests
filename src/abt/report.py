"""Markdown report. Contains ids, counts and metrics only; no tool free text."""

from __future__ import annotations


def _fmt(r: dict) -> str:
    if r["value"] is None:
        return "—"
    ci = r.get("wilson95")
    return f"{r['value']:.2f} ({r['k']}/{r['n']})" + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else "")


def error_section(errors: dict[str, list[dict]]) -> list[str]:
    """Tool failures behind `error` verdicts. Full stderr is under .work/<tool>-errors/."""
    if not errors:
        return []
    lines = ["", "## Errors", "", "| tool | fixture | exit | stderr (first 300 chars) |", "|---|---|---|---|"]
    for tool, entries in sorted(errors.items()):
        for e in entries:
            text = e["stderr"].replace("|", "\\|")
            lines.append(f"| {tool} | {e['fixture_id']} | {e['returncode']} | {text} |")
    return lines


def render(scores: dict) -> str:
    cov = scores["coverage"]
    lines = [
        f"# aws-baseline-tests report: {scores['experiment']}",
        "",
        f"- run_id: `{scores['run_id']}`",
        f"- CIS AWS Foundations {scores['cis_version']} (provisional, see specs/cis/VERSION)",
        f"- fixtures: {scores['fixtures']['total']} ({scores['fixtures']['compliant']} compliant, "
        f"{scores['fixtures']['mutant']} mutants, {scores['fixtures']['multi_violation']} multi-violation)",
        f"- tools: {', '.join(scores['tools'])}",
        "",
        "## Coverage (catalog, draft classes)",
        "",
        "Classes are single-author drafts. `E` is not measured until v0.2, so the v0.1 RAC "
        "counts S-state items only.",
        "",
        "| scope | items | unclassified | DeclarativeCoverage | RAC_strict (v0.1, S-state only) | implemented static |",
        "|---|---|---|---|---|---|",
    ]
    for label, c in cov.items():
        lines.append(f"| {label} | {c['items']} | {c['unclassified']} | {_fmt(c['declarative_coverage'])} | "
                     f"{_fmt(c['rac_strict_v01_static_only'])} | {_fmt(c['implemented_static'])} |")
    lines += ["", "## Accuracy on Q_v", "",
              "VDR counts only `fail` on single-violation mutants; `na`/`error` count against it "
              "(see Abstain). FPR counts `fail` on compliant fixtures.", "",
              "| tool | \\|Q_v\\| | VC | macro VDR [bootstrap 95%] | macro FPR |",
              "|---|---|---|---|---|"]
    for tool, acc in scores["accuracy"].items():
        mv, mf = acc["macro_VDR"], acc["macro_FPR"]
        mv_s = "—" if mv["value"] is None else f"{mv['value']:.2f} [{mv['bootstrap95'][0]:.2f}, {mv['bootstrap95'][1]:.2f}]"
        mf_s = "—" if mf["value"] is None else f"{mf['value']:.2f}"
        lines.append(f"| {tool} | {len(acc['Q_v'])} | {_fmt(acc['VC'])} | {mv_s} | {mf_s} |")
    lines += ["", "## Per item", "",
              "| item | tool | N | P | VDR | FPR | Abstain | missed mutants |",
              "|---|---|---|---|---|---|---|---|"]
    for tool, acc in scores["accuracy"].items():
        for q, it in acc["items"].items():
            missed = ", ".join(it["missed"]) or ""
            lines.append(f"| {q} | {tool} | {it['N']} | {it['P']} | {_fmt(it['VDR'])} | "
                         f"{_fmt(it['FPR'])} | {_fmt(it['Abstain'])} | {missed} |")
    lines += error_section(scores.get("errors", {}))
    if scores["fixture_problems"]:
        lines += ["", "## Fixture problems", ""] + [f"- {p}" for p in scores["fixture_problems"]]
    lines.append("")
    return "\n".join(lines)
