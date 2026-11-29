"""Markdown report. Contains ids, counts and metrics only; no tool free text."""

from __future__ import annotations


def _fmt(r: dict) -> str:
    if r is None or r.get("value") is None:
        return "—"
    if "weighted_k" in r:
        return f"{r['value']:.2f} ({r['weighted_k']:g}/{r['n']})"
    ci = r.get("wilson95")
    return f"{r['value']:.2f} ({r['k']}/{r['n']})" + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else "")


def _boot(m: dict) -> str:
    if m["value"] is None:
        return "—"
    lo, hi = m["bootstrap95"]
    return f"{m['value']:.2f} [{lo:.2f}, {hi:.2f}]"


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


def _accuracy_table(title: str, accs: dict, note: str, excluded_label: str = "not covered") -> list[str]:
    lines = ["", f"## {title}", "", note, "",
             f"| tool | \\|Q_v\\| | {excluded_label} | VC | VC^0.9 | macro VDR [bootstrap 95%] | macro FPR | micro VDR | micro FPR |",
             "|---|---|---|---|---|---|---|---|---|"]
    for tool, acc in accs.items():
        lines.append(
            f"| {tool} | {len(acc['Q_v'])} | {len(acc['not_covered'])} | {_fmt(acc['VC'])} | "
            f"{_fmt(acc['VC_0.9'])} | {_boot(acc['macro_VDR'])} | {_boot(acc['macro_FPR'])} | "
            f"{_fmt(acc['micro_VDR'])} | {_fmt(acc['micro_FPR'])} |")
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
        f"- bootstrap resamples: {scores['bootstrap_resamples']}",
        "",
        "## Coverage (catalog, draft classes)",
        "",
        "Classes are single-author drafts. `E` is not measured until v0.2, so the v0.1 RAC "
        "counts S-state items only. The weighted column counts `partial` items as 0.5.",
        "",
        "| scope | items | unclassified | DeclarativeCoverage | RAC_strict (v0.1, S-state only) | weighted | implemented static |",
        "|---|---|---|---|---|---|---|",
    ]
    rows = []
    for label, c in cov.items():
        rows.append((label, c))
        rows += [(f"{label} / section {s}", b) for s, b in c["by_section"].items()]
        rows += [(f"{label} / {lv}", b) for lv, b in c["by_level"].items()]
    for label, c in rows:
        lines.append(f"| {label} | {c['items']} | {c['unclassified']} | {_fmt(c['declarative_coverage'])} | "
                     f"{_fmt(c['rac_strict_v01_static_only'])} | "
                     f"{_fmt(c['rac_strict_v01_static_only_partial_weighted'])} | "
                     f"{_fmt(c['implemented_static'])} |")
    lines += _accuracy_table(
        f"Accuracy on the common item set ({len(scores['common_Q_v'])} items)",
        scores["accuracy_common"],
        "Main cross-tool comparison: only items every tool has a check for and that meet the "
        "minimum fixture counts.", excluded_label="outside common set")
    lines += _accuracy_table(
        "Accuracy per tool (own Q_v)", scores["accuracy"],
        "Each tool on the items it covers. `not covered`: items in Q_v with no mapped check "
        "for that tool; they are listed, not scored as failures. VDR counts only `fail` on "
        "single-violation mutants; `na`/`error` count against it (see Abstain).")
    if scores["comparisons"]:
        lines += ["", "## Paired comparisons (item-level VDR difference)", "",
                  "| tools | items | mean diff [bootstrap 95%] | sign test +/−/tie | p | p (Holm) |",
                  "|---|---|---|---|---|---|"]
        for c in scores["comparisons"]:
            st = c["sign_test"]
            lines.append(f"| {c['tools'][0]} − {c['tools'][1]} | {len(c['items'])} | {_boot(c['VDR_diff'])} | "
                         f"{st['positive']}/{st['negative']}/{st['ties']} | {st['p_two_sided']:.3f} | "
                         f"{st['p_holm']:.3f} |")
    lines += ["", "## Per item", "",
              "| item | tool | N | P | VDR | VDR (error=fail) | FPR | FPR (error=fail) | Abstain | missed mutants |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for tool, acc in scores["accuracy"].items():
        for q, it in acc["items"].items():
            if not it["covered"]:
                lines.append(f"| {q} | {tool} | {it['N']} | {it['P']} | not covered | | | | | |")
                continue
            lines.append(f"| {q} | {tool} | {it['N']} | {it['P']} | {_fmt(it['VDR'])} | "
                         f"{_fmt(it['VDR_error_as_fail'])} | {_fmt(it['FPR'])} | "
                         f"{_fmt(it['FPR_error_as_fail'])} | {_fmt(it['Abstain'])} | "
                         f"{', '.join(it['missed'])} |")
    lines += error_section(scores.get("errors", {}))
    if scores["fixture_problems"]:
        lines += ["", "## Fixture problems", ""] + [f"- {p}" for p in scores["fixture_problems"]]
    lines.append("")
    return "\n".join(lines)
