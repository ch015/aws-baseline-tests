"""Render a ScanReport: Markdown and single-file HTML for people, JSON and SARIF 2.1.0
for machines. Nothing here reads the network or the account."""

from __future__ import annotations

import html
import json
import posixpath
from pathlib import Path

from .scan import ScanReport

INFO_URI = "https://github.com/ch015/aws-baseline-tests"
SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
_ICON = {"fail": "FAIL", "error": "ERROR", "undetermined": "undetermined", "pass": "pass", "na": "n/a"}


def _target_line(r: ScanReport) -> str:
    t = r.target
    if r.mode == "account":
        where = f" via {t['endpoint_url']} (local emulator)" if t.get("endpoint_url") else ""
        return f"account {t['account']} ({t['principal']}), regions {', '.join(t['regions'])}{where}"
    return f"{t.get('kind', 'plan')} {t.get('path', '?')}"


def _ordered(r: ScanReport):
    rank = {"fail": 0, "error": 1, "undetermined": 2, "na": 3, "pass": 4}
    return sorted(r.results, key=lambda x: (rank[x.status], tuple(int(p) for p in x.cis_id.split(".")),
                                            x.region or ""))


def to_markdown(r: ScanReport, *, max_resources: int = 20) -> str:
    s = r.summary()
    lines = [f"# abt scan {r.mode}", "",
             f"- target: {_target_line(r)}",
             f"- CIS AWS Foundations Benchmark {r.cis_version} (own-words summaries; not the benchmark text)",
             f"- abt {r.version}, {r.generated_at}",
             f"- result: **{s['fail']} fail**, {s['error']} error, {s['undetermined']} undetermined, "
             f"{s['pass']} pass, {s['na']} not applicable",
             ""]
    lines += [f"> {n}" for n in r.notes]
    if r.notes:
        lines.append("")
    lines += ["| status | CIS | level | check | region | detail |", "|---|---|---|---|---|---|"]
    for x in _ordered(r):
        lines.append(f"| {_ICON[x.status]} | {x.cis_id} | {x.level.replace('Level ', 'L')} | {x.title} | "
                     f"{x.region or '-'} | {x.reason.replace('|', '/')} |")
    sections = (("What to fix", ("fail",)),
                ("Check by hand", ("error", "undetermined")))  # not decided: abt could not tell
    for heading, wanted in sections:
        chosen = [x for x in _ordered(r) if x.status in wanted]
        if chosen:
            lines += ["", f"## {heading}", ""]
        for x in chosen:
            where = f" ({x.region})" if x.region else ""
            lines += [f"### {x.cis_id} {x.title}{where}: {x.status}", "", x.reason, ""]
            for res in x.resources[:max_resources]:
                loc = f" ({x.locations[res]})" if res in x.locations else ""
                lines.append(f"- `{res}`{loc}")
            if len(x.resources) > max_resources:
                lines.append(f"- ... and {len(x.resources) - max_resources} more (see the JSON output)")
            if x.resources:
                lines.append("")
            if x.why:
                lines += [f"Why: {x.why}", ""]
            if x.fix:
                lines += [f"Fix: {x.fix}", ""]
            if x.docs:
                lines += ["AWS documentation: " + ", ".join(x.docs), ""]
    if r.stats:
        lines += ["", "## Run", "", "```", json.dumps(r.stats, indent=1, sort_keys=True)[:4000], "```"]
    return "\n".join(lines).rstrip() + "\n"


_CSS = """body{font:14px/1.45 system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#1b1f24}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #d0d7de;padding:.35rem .5rem;text-align:left;vertical-align:top}
.fail{color:#b42318;font-weight:600}.error,.undetermined{color:#9a6700;font-weight:600}.pass{color:#1a7f37}.na{color:#57606a}
code{background:#f6f8fa;padding:0 .2rem}details{margin:.6rem 0;border:1px solid #d0d7de;border-radius:6px;padding:.4rem .7rem}
summary{cursor:pointer}@media(prefers-color-scheme:dark){body{background:#0d1117;color:#e6edf3}code{background:#161b22}
td,th{border-color:#30363d}details{border-color:#30363d}.fail{color:#ff7b72}.error,.undetermined{color:#d29922}.pass{color:#3fb950}.na{color:#8b949e}}"""


def to_html(r: ScanReport, *, max_resources: int = 200) -> str:
    e = html.escape
    s = r.summary()
    rows = "".join(
        f"<tr><td class='{x.status}'>{_ICON[x.status]}</td><td>{e(x.cis_id)}</td><td>{e(x.level)}</td>"
        f"<td>{e(x.title)}</td><td>{e(x.region or '-')}</td><td>{e(x.reason)}</td></tr>" for x in _ordered(r))
    details = []
    for x in _ordered(r):
        if x.status not in ("fail", "error", "undetermined"):
            continue
        res = "".join(f"<li><code>{e(v)}</code>{(' ' + e(x.locations[v])) if v in x.locations else ''}</li>"
                      for v in x.resources[:max_resources])
        more = f"<li>... {len(x.resources) - max_resources} more</li>" if len(x.resources) > max_resources else ""
        docs = "".join(f"<li><a href='{e(d)}' rel='noreferrer'>{e(d)}</a></li>" for d in x.docs)
        details.append(
            f"<details open><summary class='{x.status}'>{e(x.cis_id)} {e(x.title)}"
            f"{(' (' + e(x.region) + ')') if x.region else ''}: {x.status}</summary>"
            f"<p>{e(x.reason)}</p><ul>{res}{more}</ul><p><b>Why.</b> {e(x.why)}</p>"
            f"<p><b>Fix.</b> {e(x.fix)}</p><ul>{docs}</ul></details>")
    notes = "".join(f"<p><i>{e(n)}</i></p>" for n in r.notes)
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>abt scan {e(r.mode)}</title><style>{_CSS}</style></head><body>"
            f"<h1>abt scan {e(r.mode)}</h1><p>{e(_target_line(r))}<br>CIS AWS Foundations Benchmark "
            f"{e(r.cis_version)} (own-words summaries) · abt {e(r.version)} · {e(r.generated_at)}</p>"
            f"<p><span class='fail'>{s['fail']} fail</span> · <span class='error'>{s['error']} error</span> · "
            f"<span class='undetermined'>{s['undetermined']} undetermined</span> · "
            f"<span class='pass'>{s['pass']} pass</span> · <span class='na'>{s['na']} not applicable</span></p>"
            f"{notes}<table><thead><tr><th>status</th><th>CIS</th><th>level</th><th>check</th><th>region</th>"
            f"<th>detail</th></tr></thead><tbody>{rows}</tbody></table><h2>What to fix and check by hand</h2>"
            f"{''.join(details) or '<p>Nothing failed and every item was decided.</p>'}</body></html>\n")


def to_json(r: ScanReport) -> str:
    return json.dumps(r.to_dict(), indent=1, sort_keys=True, default=str) + "\n"


def _rule_id(cis_id: str) -> str:
    return f"CIS-AWS-{cis_id}"


def to_sarif(r: ScanReport) -> str:
    rules, seen = [], set()
    for x in r.results:
        if x.cis_id in seen:
            continue
        seen.add(x.cis_id)
        rules.append({
            "id": _rule_id(x.cis_id), "name": f"CIS {x.cis_id}",
            "shortDescription": {"text": x.title},
            "fullDescription": {"text": x.why or x.title},
            "help": {"text": x.fix or x.title},
            **({"helpUri": x.docs[0]} if x.docs else {}),
            "defaultConfiguration": {"level": "error" if x.level == "Level 1" else "warning"},
            "properties": {"tags": ["security", "cis-aws", x.level]},
        })
    results = []
    for x in r.results:
        if x.status not in ("fail", "error", "undetermined"):
            continue
        level = "note" if x.status != "fail" else ("error" if x.level == "Level 1" else "warning")
        targets = x.resources or [x.region or "account"]
        for res in targets:
            loc: dict = {"logicalLocations": [{"fullyQualifiedName": res,
                                                "kind": "resource" if r.mode == "iac" else "object"}]}
            if res in x.locations:
                path, _, line = x.locations[res].rpartition(":")
                if r.source_prefix:
                    path = posixpath.normpath(posixpath.join(r.source_prefix, path))
                loc["physicalLocation"] = {"artifactLocation": {"uri": path, "uriBaseId": "%SRCROOT%"},
                                           "region": {"startLine": int(line)}}
            msg = f"{x.title}: {res}" + (f" ({x.region})" if x.region else "")
            if x.status != "fail":
                msg = f"Not decided ({x.reason}): {x.title}: {res}"
            results.append({"ruleId": _rule_id(x.cis_id), "level": level, "message": {"text": msg},
                            "locations": [loc],
                            "partialFingerprints": {"abt/v1": f"{x.cis_id}|{x.region or ''}|{res}"}})
    doc = {"$schema": SARIF_SCHEMA, "version": "2.1.0", "runs": [{
        "tool": {"driver": {"name": "abt", "version": r.version, "informationUri": INFO_URI, "rules": rules}},
        "results": results,
        "properties": {"mode": r.mode, "target": r.target, "summary": r.summary()},
    }]}
    return json.dumps(doc, indent=1, sort_keys=True, default=str) + "\n"


WRITERS = {"md": ("report.md", to_markdown), "html": ("report.html", to_html),
           "json": ("findings.json", to_json), "sarif": ("findings.sarif", to_sarif)}


def write_all(r: ScanReport, out_dir: Path, formats: list[str]) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for fmt in formats:
        name, fn = WRITERS[fmt]
        p = out_dir / name
        p.write_text(fn(r), encoding="utf-8")
        paths.append(p)
    return paths
