"""Markdown report for a runtime (emulator) run. Ids, counts and metrics only."""

from __future__ import annotations

from .report import _accuracy_table, _fmt, error_section


def _esc(text: str) -> str:
    return str(text).replace("|", "\\|")


def render_runtime(scores: dict, deviations: list[dict]) -> str:
    rt = scores["runtime"]
    rt_tools = [t for t in scores["tools"] if t.startswith("ours-runtime@")]
    lines = [
        f"# aws-baseline-tests runtime report: {scores['experiment']}",
        "",
        f"- run_id: `{scores['run_id']}`",
        f"- fixtures: {rt['fixtures_selected']} of {rt['fixtures_total']} "
        f"({scores['fixtures']['compliant']} compliant, {scores['fixtures']['mutant']} mutants)",
        f"- items with a runtime check: {len(rt['items'])} ({', '.join(rt['items'])})",
        "- backends: " + "; ".join(
            f"{b} (lineage {i['lineage']}, {i.get('kind')} {i.get('version')}"
            + (f", {i['image']}" if i.get("image") else "")
            + (f", ran {i['platform']} {i.get('platform_digest')}, Docker Engine {i.get('docker_server_version')}"
               if i.get("platform") else "") + ")" for b, i in rt["backends"].items()),
        "- every backend is an emulator on loopback. Agreement here is **agreement between emulators and "
        "with the reviewed expectations**, not agreement with AWS (DESIGN §6.3).",
        "",
        *([f"- **INCOMPLETE RUN**: {b}: {len(v)} fixture(s) did not finish ("
           + "; ".join(sorted({x['reason'] for x in v}))[:300] + "). Their verdicts are `error`; "
           "do not compare these numbers with a complete run." for b, v in rt.get("incomplete", {}).items()]),
        *([f"- **backend did not start**: {b}: {'; '.join(e)}" for b, e in rt.get("backend_start_errors", {}).items()]),
        "",
        "## Deploy Success",
        "",
        "| backend | Deploy Success [Wilson 95%] | failed fixtures |",
        "|---|---|---|",
    ]
    for bid, d in rt["deploy_success"].items():
        failed = "; ".join(f"{fid}: {_esc(err)[:160]}" for fid, err in d["failed"].items()) or "—"
        lines.append(f"| {bid} | {_fmt(d)} | {failed} |")

    lines += ["", "## Egress gate", "",
              "Requests that tried to reach a host other than the emulator (refused locally, never sent):", ""]
    for bid, e in rt["egress"].items():
        lines.append(f"- {bid}: {e['refused']} refused")
    if rt.get("container_egress"):
        lines += ["", "Emulator container sockets, sampled after every fixture (`/proc/net`, Docker backends). "
                  "A sample sees open TCP sockets and those closed in the last 60 s, not short UDP "
                  "exchanges; peers outside loopback and private ranges:", ""]
        for bid, e in rt["container_egress"].items():
            peers = ", ".join(e["external_peers"]) or "none"
            lines.append(f"- {bid}: {e['samples']} sample(s), external peers: {peers}")

    lines += _accuracy_table(
        "Accuracy against the reviewed expectations", scores["accuracy"],
        "Same rules as the static report (DESIGN §6.2): `na` and `error` stay in the denominator, so a "
        "failed apply counts against the runtime tool here. Each runtime tool is scored on Q_{v,b}, the "
        "items whose Attribute Support on its backend is 1; the excluded column counts eligible items "
        "outside it. ours-static is the v0.1 Rego policy set on the same fixtures.",
        excluded_label="outside Q_v / Q_v,b")
    for t, q_vb in rt.get("Q_v_b", {}).items():
        sup = rt["attribute_support"][t]
        partial = [q for q in rt["items"] if q not in q_vb and sup[q]["n"]]
        unexercised = [q for q in rt["items"] if q not in q_vb and not sup[q]["n"]]
        lines.append(f"- Q_v,b for {t}: {len(q_vb)} item(s)"
                     + (f"; Attribute Support below 1: {', '.join(partial)}" if partial else "")
                     + (f"; not exercised by these fixtures: {', '.join(unexercised)}" if unexercised else ""))
    if rt.get("accuracy_deployed"):
        lines += _accuracy_table(
            "Accuracy on fixtures that deployed", rt["accuracy_deployed"],
            "Same scoring, restricted to the fixtures whose `tofu apply` succeeded on that backend. "
            "It separates check results from emulator or fixture apply failures; it is not the main metric.",
            excluded_label="outside Q_v,b")
        for t, acc in rt["accuracy_deployed"].items():
            if acc["excluded_deploy_failed"]:
                lines.append(f"- {t}: left out {len(acc['excluded_deploy_failed'])} fixture(s) that did not deploy")

    lines += ["", "## Attribute Support", "",
              "Share of each item's catalog (service, API) pairs that answered with a value on at least one fixture.", "",
              "| item | " + " | ".join(rt_tools) + " |", "|---|" + "---|" * len(rt_tools)]
    for q in rt["items"]:
        cells = []
        for t in rt_tools:
            s = rt["attribute_support"][t][q]
            cell = _fmt(s) if s["n"] else "not exercised"
            if s["unsupported"]:
                cell += f" missing: {', '.join(s['unsupported'])}"
            cells.append(cell)
        lines.append(f"| {q} | " + " | ".join(cells) + " |")

    lines += ["", "## Static–Runtime agreement (DESIGN §6.4)", "",
              "Pairs where both ours-static and the runtime check decided pass/fail.", "",
              "| backend | agreement | comparable rate | κ | disagreeing (item: fixtures) |", "|---|---|---|---|---|"]
    for t, a in rt["static_runtime_agreement"].items():
        dis = "; ".join(f"{q}: {', '.join(v['disagreements'])}" for q, v in a["per_item"].items()
                        if v["disagreements"]) or "—"
        lines.append(f"| {t} | {_fmt(a['agreement'])} | {_fmt(a['comparable_rate'])} | {a['kappa']} | {dis} |")

    if rt["backend_agreement"]:
        lines += ["", "## Backend agreement", "",
                  "| pair | kind | agreement | comparable rate | κ |", "|---|---|---|---|---|"]
        for a in rt["backend_agreement"]:
            lines.append(f"| {a['a']} vs {a['b']} | {a['pair_kind']} | {_fmt(a['agreement'])} | "
                         f"{_fmt(a['comparable_rate'])} | {a['kappa']} |")
        lines += ["", "Shared-implementation pairs (same lineage) are reported for completeness and are not "
                  "fidelity evidence."]

    ej = rt.get("e_judgments")
    if ej:
        strict = [q for q, v in ej.items() if v["E_strict"]]
        lenient = [q for q, v in ej.items() if v["E_lenient"] and not v["E_strict"]]
        lines += ["", "## E_strict / E_lenient (DESIGN §7.3)", "",
                  "A backend confirms an item when the item is in its Q_v,b and every deployed fixture with a "
                  "reviewed expectation got the expected verdict. E_strict needs two different lineages to "
                  "confirm; E_lenient one. Emulator agreement only, not AWS.", "",
                  f"- E_strict ({len(strict)}): {', '.join(strict) or '—'}",
                  f"- E_lenient only ({len(lenient)}): {', '.join(lenient) or '—'}",
                  f"- neither ({len(ej) - len(strict) - len(lenient)}): "
                  + (", ".join(q for q, v in ej.items() if not v["E_lenient"]) or "—"), "",
                  "| item | E_strict | E_lenient | " + " | ".join(next(iter(ej.values()))["backends"]) + " |",
                  "|---|---|---|" + "---|" * len(next(iter(ej.values()))["backends"])]
        for q, v in ej.items():
            cells = []
            for b in v["backends"].values():
                if not b["in_Q_v_b"]:
                    cells.append("outside Q_v,b")
                elif b["confirms"]:
                    cells.append(f"confirms ({b['compared']})")
                else:
                    cells.append(f"{len(b['mismatches'])}/{b['compared']} differ")
            lines.append(f"| {q} | {'yes' if v['E_strict'] else 'no'} | {'yes' if v['E_lenient'] else 'no'} | "
                         + " | ".join(cells) + " |")

    lines += ["", "## Deviations (runtime verdict ≠ reviewed expectation)", "",
              f"{len(deviations)} record(s); full list in `deviations.json`. Each needs a human decision "
              "(emulator deviation, fixture or expectation error, or check error); see docs/adjudication.md.", ""]
    if deviations:
        lines += ["| backend | item | fixture | expected | observed | detail |", "|---|---|---|---|---|---|"]
        for d in deviations:
            lines.append(f"| {d['backend']} | {d['cis_id']} | {d['fixture_id']} | {d['expected']} | "
                         f"{d['observed']} | {_esc(d['detail'])[:200]} |")

    un = rt["unverifiable"]
    lines += ["", "## Not verifiable on these emulators", ""]
    if un["implemented_items"]:
        lines += ["Items with a runtime check that did not reach a verdict or lacked an API value:", ""]
        for q, per in un["implemented_items"].items():
            for t, reasons in per.items():
                lines.append(f"- {q} on {t}: {'; '.join(reasons)}")
    else:
        lines.append("Every item with a runtime check reached pass/fail on at least one fixture with full Attribute Support.")
    if un["not_exercised"]:
        lines += ["", "Not exercised by the selected fixtures (no resource of that kind): "
                  + ", ".join(f"{q} ({len(ts)} backend(s))" for q, ts in un["not_exercised"].items())]
    lines += ["", f"Catalog items without a runtime check ({len(un['catalog_items'])}), by reason:", ""]
    for why, n in un["catalog_reason_counts"].items():
        lines.append(f"- {n}: {why}")
    lines += ["", "Per-item reasons are in `scores.json` → `runtime.unverifiable.catalog_items`."]
    lines += error_section(scores.get("errors", {}))
    return "\n".join(lines) + "\n"
