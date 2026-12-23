"""Static audit pages. No client-side statistics or external resources."""

import shutil
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from urllib.parse import unquote

from . import store
from .campaign import MISSING, identity, lookup
from .report import INPUT_CHANGES, key

LABELS = {
    "recovered": "Non-SKIP to PASS",
    "coverage": "SKIP → PASS",
    "regression_candidate": "Possible regression",
    "lost_coverage": "PASS → SKIP",
    "now_skipped": "Now skipped",
    "newly_exercised": "No longer skipped",
    "unchanged": "Unchanged",
    "changed": "Other change",
    "scope": "Different scope",
    "ambiguous": "Ambiguous path",
    "unobserved": "Missing verdict",
    "reason_changed": "Different diagnostic",
    "flags_changed": "Coverage flags changed",
    "definition_changed": "Test level changed",
    "targeted": "Targeted",
    "coverage_gap": "Missing entry coverage",
    "inventory_changed": "Inventory changed",
    "test_definition": "Test package changed",
    "before_baseline": "Before baseline",
    "platform": "Different platform",
    "profile": "Different profile",
    "incomplete": "Incomplete evidence",
    "possible_rename_unpaired": "Paths disappeared on one side and appeared on the other; possible renames were not paired",
}


def link(url, text):
    return f'<a href="{escape(url)}">{escape(text)}</a>'


def run_link(rid):
    return link(f"run-{rid}.html", rid) if rid else "—"


def case_label(cid):
    collection, _, path = cid.partition(":")
    return collection + ":" + " / ".join(unquote(part) for part in path.split("/"))


def case_link(cid):
    entry, separator, source = cid.partition("/!unknown/")
    if separator:
        rid, line = source.rsplit("/", 1)
        return link(f"run-{rid}.html#obs-{key(cid)}", f"{case_label(entry)} / Unresolved observation ({rid}:L{line})")
    return link(f"case-{key(cid)}.html", case_label(cid))


def collection(name):
    return f"collection-{key(name)}.html"


def table(headers, rows):
    head = "".join(f"<th>{t}</th>" for t in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def labels(tokens):
    return " · ".join(escape(LABELS.get(x, x)) for x in tokens)


def details(title, body):
    return f"<details><summary>{title}</summary>{body}</details>"


def page(site, file, title, body):
    nav = '<header><nav><b>kselftest</b><a href="index.html">Overview</a><a href="runs.html">Attempts</a><a href="tests.html">Test index</a><a href="README.md">Markdown</a><a href="entries.csv">Entry CSV</a><a href="subtests.csv">Child CSV</a><a href="ledger.json">Ledger JSON</a><a href="overview.json">Overview JSON</a></nav></header>'
    title = escape(title)
    (site / file).write_text(
        f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} · ksledger</title><link rel="stylesheet" href="history.css">{nav}<main><h1>{title}</h1>{body}<footer>Observed changes do not establish causation. Verdicts come from archived serial output; unobserved does not mean skipped.</footer></main></html>',
        encoding="utf8",
    )


def chart(o):
    ids = o["trend"]
    width = max(660, len(ids) * 124)
    anchors = []
    grid = []
    for percent in (0, 50, 100):
        y = 133 - percent
        grid.append(
            f'<text x="0" y="{y + 5}">{percent}%</text><path stroke="#dae6ed" d="M48 {y} H{width}"/>'
        )
    for n, rid in enumerate(ids):
        attempt = o["runs"][rid]
        rate, total = attempt["pass_rate"], attempt["denominator"]
        count = attempt["counts"].get("PASS", 0)
        x = round(104 + (width - 188) * n / max(1, len(ids) - 1), 2) if len(ids) > 1 else width // 2
        y = round(133 - rate, 2) if rate is not None else 157
        color = "#6746a1" if attempt["scope"] == "targeted" else "#007861"
        fill = "white" if incomplete(attempt) else color
        if attempt["scope"] == "targeted":
            marker = f'<path d="M{x} {y - 6} l6 6 -6 6 -6 -6 z" fill="{fill}" stroke="{color}" stroke-width="2"/>'
        else:
            marker = f'<circle cx="{x}" cy="{y}" r="6" fill="{fill}" stroke="{color}" stroke-width="2"/>'
        value = f"{count}/{total}" if rate is not None else "N/A"
        title = f"{rid} · {attempt['version']} · {attempt['scope'].title()} · {evidence_state(attempt)} · {value}"
        label = rid if len(rid) < 15 else rid[:12] + "…"
        anchors.append(
            f'<a href="run-{rid}.html"><title>{escape(title)}</title><g text-anchor="middle">{marker}<text x="{x}" y="{round(y - 10, 2)}">{value}</text><text x="{x}" y="182" fill="#006686">{label}</text></g></a>'
        )
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 190" style="min-width:{max(320, len(ids) * 100)}px" role="group" aria-label="Pass rate by attempt">{"".join(grid)}{"".join(anchors)}</svg>'




def tally_headers(distributions):
    return ["PASS", "FAIL", "SKIP", *sorted(set().union(*distributions) - {"PASS", "FAIL", "SKIP"})]


def tally_cells(numbers, headers):
    return [f'<i class="{s}">{numbers.get(s, 0)}</i>' for s in headers]


def evidence_link(item):
    if e := item["evidence"]:
        folder = e["file"].rsplit("/", 1)[0]
        n = e["end"]
        return link(f"{folder}/lines/{(n - 1) // 1000 + 1}.html#L{n}", f"L{n}")
    return ""


def status(item):
    s = item["status"]
    evidence = evidence_link(item)
    text = f'<i class="{s}">{s}</i>' + evidence
    if item["reason"]:
        text += "<small>" + escape(item["reason"]) + "</small>"
    if item.get("identity_source") == "wrapper_start" or item.get("parent_identity_source") == "wrapper_start":
        text += "<small>Parent identity from wrapper start: " + evidence_link(
            {"evidence": item["identity_evidence"]}
        ) + "; parent verdict missing</small>"
    for obs in item.get("observations", []):
        text += "<br>" + status(obs)
    if item.get("flags"):
        text += "<small>" + labels(item["flags"]) + "</small>"
    return text


def incomplete(point):
    return not point["complete"] or point["missing"] > 0


def evidence_state(point):
    label = "Incomplete" if incomplete(point) else "Complete"
    if not point["observed"]:
        label += " · No entry verdicts"
    return label


def scope_label(point):
    if point["scope"] == "full":
        return "Full"
    requested = point["requested"]
    return "Targeted only · " + escape(requested if isinstance(requested, str) else ", ".join(requested))


def overview(site, o, runs):
    audit = o["fixed_baseline"]
    points = o["runs"]
    svg = chart(o)
    (site / "trend.svg").write_text(svg, encoding="utf8")

    def row(k):
        p = points[k]
        rate = p["pass_rate"]
        return [
            run_link(k),
            escape(p["version"]),
            escape(runs[k]["change"]["title"]),
            scope_label(p),
            escape(p["platform"]) + " · " + escape(p["profile"]),
            evidence_state(p) + "<small>" + escape(p["execution_status"]) + "</small>",
            p["counts"].get("PASS", 0),
            p["denominator"],
            p["installed"],
            p["missing"],
            " · ".join(INPUT_CHANGES[x] for x in p["changes_since_previous"]) or "—",
            f"{rate:.2f}%" if rate is not None else "N/A",
        ]

    headers = ["Attempt", "Version", "Change", "Scope", "Platform / Profile", "Evidence", "PASS", "Planned", "Installed", "Missing", "Input changes from prior attempt", "Pass rate"]
    body = f'<p>Latest attempt: {run_link(o["latest_attempt"])}</p><section><div class="plot">{svg}</div>'
    body += '<p class="muted">Every archived attempt appears in archive order. The rate is observed PASS divided by the attempt’s planned entry total (all installed entries for a full run, only the selected entries for a targeted run). Missing verdicts stay in the denominator. N/A means no usable entry verdicts. Child verdicts are not added.</p>'
    body += '<p class="muted">Circles: full runs. Diamonds: targeted runs. Open markers: incomplete evidence. Targeted rates are not full-suite results. Rates are descriptive, not like-for-like comparisons across different setups or inventories.</p></section>'
    latest = o["collection_run"]
    snapshot = "latest complete full run" if o["latest_complete_full"] else "latest attempt"
    if runs[latest].get("notice"):
        body += '<p class="muted">' + escape(runs[latest]["notice"]) + "</p>"
    body += f"<h2>Collections in the {snapshot} · {run_link(latest)}</h2>"
    body += "<p>" + scope_label(points[latest]) + " · " + evidence_state(points[latest]) + "</p>"
    body += '<p class="muted">Snapshot counts include only this attempt’s planned entries, not unselected installed entries or a union of attempts.</p>'
    collections = o["collections"]
    states = tally_headers(g["counts"] for g in collections.values())
    body += table(
        ["#", "Collection", *states, "Details"],
        [
            (i, escape(name), *tally_cells(g["counts"], states), link(collection(name), "Open →"))
            for i, (name, g) in enumerate(collections.items(), 1)
        ],
    )
    body += "<h2>Fixed-baseline audit</h2>"
    if audit:
        a, b = audit["baseline"], audit["latest_comparable"]
        total = audit["denominator"]
        before, after = (audit["runs"][rid]["counts"].get("PASS", 0) for rid in (a, b))
        body += f'<p>Baseline {run_link(a)} → latest comparable {run_link(b)} · PASS {before}/{total} → {after}/{total} ({audit["delta_pp"]:+.2f} percentage points)</p>'
        body += '<p class="muted">This secondary audit uses only complete full attempts matching the baseline platform, profile, test package and installed inventory.</p>'
        if a != b:
            body += "<p>" + link(f"run-{b}.html#vs-{a}", "View baseline comparison →") + "</p>"
        body += details("Audit eligibility by attempt", table(
            ["Attempt", "Fixed-baseline audit"],
            [(run_link(k), labels(p["excluded"]) or "Comparable") for k, p in audit["runs"].items()],
        ))
        pending = [(run_link(k), case_link(c)) for k, p in audit["runs"].items() for c in p["pending"]]
        if pending:
            body += "<h2>Targeted gains not seen again in a comparable full descendant</h2>" + table(
                ["Attempt", "Entry or child"], pending
            )
    else:
        body += '<p>No eligible complete full run is available for a fixed baseline. Targeted and incomplete attempts do not establish full-suite improvement.</p>'
    page(site, "index.html", "Pass rate by attempt", body)
    page(
        site,
        "runs.html",
        "Attempt history",
        table(
            [*headers, "Registered comparison", "Derived from"],
            [
                row(k) + [run_link(runs[k]["base"]), run_link(runs[k].get("parent_run_id"))]
                for k in reversed(points)
            ],
        ),
    )

def change_cells(row):
    cid = row["case_id"]
    anchor = f'<span id="{row["ref"]}">{case_link(cid)}</span>'
    kind = row["kind"]
    if row["comparable"]:
        desc = labels([kind])
    elif kind in {"scope", "unobserved", "ambiguous", "definition_changed"}:
        desc = "Not comparable · " + labels([kind])
    else:
        desc = "Not comparable · Observation only"
    return [anchor, status(row["before"]), status(row["after"]), desc]


def targeted_comparison(pair, result, base, planned):
    entries, sub_changes, outside = {}, [], []
    for row in pair["changes"]:
        cid = row["case_id"]
        if row["after"]["status"] == "OUT_OF_SCOPE":
            outside.append(row)
        elif cid in planned:
            entries[cid] = row
        else:
            sub_changes.append(row)

    headers = (pair["base_run"], pair["head_run"], "Observed change")
    rows = []
    for cid in planned:
        if cid in entries:
            rows.append(change_cells(entries[cid]))
        else:
            current = result["cases"][cid]
            before = lookup(base, current, cid)
            rows.append([case_link(cid), status(before), status(current), "No observed change"])
    active = table(["Selected entries", *headers], rows)
    if sub_changes:
        active += table(["Child changes for selected entries", *headers], map(change_cells, sub_changes))
    excluded = (
        details(
            f"Out-of-scope comparisons · {len(outside)} rows",
            table(["Entry or child", *headers], map(change_cells, outside)),
        )
        if outside
        else ""
    )
    return active, excluded


def unresolved_observations(records, *, anchors=False):
    rows = []
    for cid, meta, item in records:
        issue = "Missing child name" if meta["identity_issue"] == "missing_name" else "Incomplete parent path"
        limitation = escape(issue)
        if meta["path"]:
            limitation += "<small>Known path fragment: " + escape(" / ".join(meta["path"])) + "</small>"
        label = case_link(cid)
        if anchors:
            label = f'<span id="obs-{key(cid)}">{label}</span>'
        observed = item.get("observations", [item])
        rows.append([label, limitation, "<br>".join(status(o) for o in observed)])
    if not rows:
        return ""
    return ('<section class="unresolved"><h2>Unresolved observations</h2>'
            '<p>These raw results lack a stable test identity. Verdicts and source lines are retained '
            'per attempt; they are not separate named tests or cross-attempt changes.</p>'
            + table(["Observation", "Identity limitation", "Verdict, diagnostic and evidence"], rows)
            + '</section>')


def run_page(site, r, outputs, diffs, related):
    rid = r["id"]
    result = outputs[rid]
    targeted = r["scope"] == "targeted"
    planned = dict.fromkeys(map(identity, result["planned"])) if targeted else None
    change = r["change"]
    folder = f"evidence/{rid}/"
    files = [
        ("manifest.txt", "Manifest"),
        ("changes.txt", "Original changes"),
        ("serial.txt", "Raw serial log"),
        ("seal.txt", "Archive seal"),
    ]
    if r["actual_config_sha256"]:
        files.append(("config.txt", "Effective .config"))
    files.extend(
        (name if name.endswith(".txt") else name + ".txt", name) for name in r.get("extras", [])
    )
    body = f"<p>{escape(r['at'])} · {escape(r['platform'])} · {escape(r['version'])} · {escape(r['profile'])} · Execution status: {escape(result['execution_status'])}</p>"
    if targeted:
        outside = sum(row["status"] == "OUT_OF_SCOPE" for row in result["cases"].values())
        excluded = f" · {outside} fixed-baseline entries out of scope" if outside else ""
        body += f'<p class="muted">Targeted only · {len(planned)} selected entries{excluded}. Not a full-suite result.</p>'
    body += f"<section><b>{escape(change['kind'])} · {escape(change['what'])}</b><p>Intent: {escape(change['why'])}</p><p>Derived from {run_link(r.get('parent_run_id'))} · Registered comparison {run_link(r['base'])} · Related attempts: {' '.join(run_link(k) for k in related) or '—'}</p>"
    body += (
        f"<p>Planned entries: {len(r['planned'])} · {r['scope'].title()} · "
        + link(f"runs/{rid}/results.json", "results.json")
        + "</p>"
    )
    body += "<p>" + " ".join(link(folder + f, t) for f, t in files) + "</p>"
    notes = {**change.get("explanation", {}), **r.get("config_reasons", {})}
    if notes:
        body += details(
            "Target and configuration notes",
            table(["Target", "Explanation"], [[escape(k), escape(v)] for k, v in notes.items()]),
        )
    body += "</section>"
    if result["issues"]:
        body += '<p class="warn">Incomplete evidence · Observation only: ' + labels(result["issues"]) + "</p>"
    if result["warnings"] or r["caveats"]:
        body += details(
            "Evidence limitations and parser warnings",
            "<p>" + labels(r["caveats"] + result["warnings"]) + "</p>",
        )
    if not diffs:
        body += "<p>No registered comparison. Showing this attempt only.</p>"
    for pair in diffs:
        a = pair["base_run"]
        label = "Registered comparison" if pair["registered"] else "Fixed-baseline comparison · Not registered"
        body += (
            f'<h2 id="vs-{a}">{label} · {run_link(a)} → {rid} · '
            + link(f"diffs/{a}/{rid}/diff.json", "diff.json")
            + "</h2>"
        )
        body += '<p class="warn">' + labels(pair["warnings"]) + "</p>"
        unpaired = pair["unpaired"]
        if any(unpaired.values()):
            body += '<p>Unpaired observations: ' + " · ".join(
                run_link(k) + f" ({len(ids)})" for k, ids in unpaired.items() if ids
            ) + ". See each attempt's unresolved observations; no cross-attempt identity is inferred.</p>"
        if targeted:
            active, excluded = targeted_comparison(pair, result, outputs[a], planned)
            body += active
        cfg = pair["config_diff"]
        if cfg is not None:
            body += (
                link(f"evidence/{a}/config.txt", a + " .config")
                + " → "
                + link(folder + "config.txt", rid + " .config")
            )
        body += (
            "<section><b>Effective .config differences</b><pre>"
            + ("Config evidence missing; cannot compare" if cfg is None else escape("\n".join(cfg)) or "No changes")
            + "</pre></section>"
        )
        if targeted:
            body += excluded
        elif pair["changes"]:
            body += table(
                ["Entry or child", a, rid, "Observed change"], map(change_cells, pair["changes"])
            )
        else:
            body += "<p>No observed change</p>"
    observed = [
        [case_link(cid), status(row)]
        for cid, row in result["cases"].items()
        if "observed_run" not in row
        and (not targeted or (row["status"] != "OUT_OF_SCOPE" and (not diffs or row["path"])))
    ]
    if observed:
        title = (
            "Entry and child verdicts"
            if not targeted
            else ("Observed children" if diffs else "Selected entries and observed children")
        )
        body += f"<h2>{title}</h2>" + table(["Entry or child", "Status and raw evidence"], observed)
    body += unresolved_observations(
        ((cid, row, row) for cid, row in result["cases"].items() if "observed_run" in row), anchors=True
    )
    page(site, f"run-{rid}.html", rid + " · " + change["title"], body)


def case_latest(meta, run, item):
    rid = run["id"]
    name = "Entry verdict" if not meta["path"] else "Case verdict"
    body = '<section class="latest"><h2>Latest selected attempt</h2>'
    body += f"<p>{run_link(rid)} · {escape(run['version'])} · {run['scope'].title()}"
    body += " · Complete</p>" if run["complete"] else " · Incomplete evidence</p>"
    seen = item["status"] not in {"UNOBSERVED", "AMBIGUOUS"}
    direct = {item["status"]: 1} if seen else {}
    rows = [(name, direct)]
    entry = run["entries"].get(meta["entry"])
    if entry and (not meta["path"] or item.get("level") == "parent"):
        path = meta["path"]
        leaves = Counter(
            s["status"] for s in entry["subs"]
            if s["status"] not in MISSING
            and (not path or (
                not s.get("ambiguous") and not s.get("unresolved_path")
                and len(s["path"]) > len(path) and s["path"][:len(path)] == path
            ))
        )
        rows.append(("Observed leaf verdicts", leaves))
        if not leaves:
            body += "<p>No child verdicts were observed for this case in this attempt.</p>"
    states = tally_headers(n for _, n in rows)
    body += table(["Level", *states], [(label, *tally_cells(n, states)) for label, n in rows])
    if not seen:
        body += "<p>No usable verdict for this case in the latest selected attempt. Earlier observations are not substituted.</p>"
    if item["evidence"] or item.get("observations"):
        caption = f"{name} and serial evidence" if seen else "Available serial evidence"
        body += f"<p>{caption}: {status(item)}</p>"
    body += "<p>" + link(f"evidence/{rid}/serial.txt", f"Raw serial log for {rid}") + "</p>"
    return body + "</section>"


def render(site, runs, outputs, catalog, pairs):
    shutil.copyfile(Path(__file__).with_name("history.css"), site / "history.css")
    o = store.read(site / "overview.json")
    overview(site, o, runs)
    changes = defaultdict(list)
    comparisons = defaultdict(list)
    related = defaultdict(list)
    for (a, b), pair in pairs.items():
        comparisons[b].append(pair)
        for row in pair["changes"]:
            changes[b, row["case_id"]].append(row)
    for k, r in runs.items():
        for ref in dict.fromkeys([r["base"], r.get("parent_run_id")]):
            if ref:
                related[ref].append(k)
    for k, r in runs.items():
        run_page(site, r, outputs, comparisons[k], related[k])
    latest = o["collection_run"]
    snapshot = "latest complete full run" if o["latest_complete_full"] else "latest attempt"
    snapshot_label = f'{latest} ({snapshot}) · {scope_label(o["runs"][latest])} · {evidence_state(o["runs"][latest])}'
    selected = {}
    for rid, r in reversed(runs.items()):
        for entry in r["planned"]:
            selected.setdefault(entry, rid)
    groups = defaultdict(list)
    children = defaultdict(list)
    unresolved = defaultdict(list)
    for cid, meta in sorted(catalog.items()):
        if "observed_run" in meta:
            unresolved[meta["entry"]].append(cid)
            continue
        groups[meta["collection"]].append(cid)
        if meta["path"]:
            children[meta["entry"]].append(cid)
    for cid, meta in catalog.items():
        if "observed_run" in meta:
            continue
        name = meta["collection"]
        relevant = selected.get(meta["entry"])
        if relevant:
            body = case_latest(meta, runs[relevant], lookup(outputs[relevant], meta, cid))
        else:
            body = "<p>No archived attempt selected this entry.</p>"
        body += "<p>" + link(collection(name), name) + " / " + case_link(identity(meta["entry"])) + "</p>"
        if not meta["path"] and children[meta["entry"]]:
            body += "<p>Historical child paths: " + " ".join(case_link(c) for c in children[meta["entry"]]) + "</p>"
        rows = []
        for rid, r in reversed(runs.items()):
            refs = []
            for row in changes[rid, cid]:
                base = row["base_run"]
                text = labels([row["kind"]]) if row["comparable"] else "Not comparable"
                label = "Fixed baseline · " if r["base"] != base else ""
                refs.append(
                    link(f"run-{rid}.html#{row['ref']}", f"{label}{base} → {rid} · {text}")
                    + " · "
                    + link(f"run-{rid}.html#vs-{base}", ".config")
                )
            item = lookup(outputs[rid], meta, cid)
            rows.append(
                [
                    run_link(rid),
                    escape(r["change"]["title"])
                    + "<small>"
                    + outputs[rid]["execution_status"]
                    + "</small>",
                    status(item),
                    run_link(r["base"]),
                    "<br>".join(refs) or "—",
                ]
            )
        if not meta["path"]:
            body += unresolved_observations(
                (c, catalog[c], outputs[catalog[c]["observed_run"]]["cases"][c])
                for c in unresolved[meta["entry"]]
            )
        body += table(["Attempt", "Change", "Status and reason", "Registered comparison", "Change records"], rows)
        page(site, f"case-{key(cid)}.html", case_label(cid), body)
    index = []
    for name, ids in groups.items():
        rows = []
        unpaired = [
            (cid, catalog[cid], outputs[catalog[cid]["observed_run"]]["cases"][cid])
            for entry, cids in unresolved.items() if entry.partition(":")[0] == name
            for cid in cids
        ]
        for cid in ids:
            m = catalog[cid]
            item = lookup(outputs[latest], m, cid)
            row = [
                case_link(cid),
                " / ".join(escape(n) for n in m["path"]) or "Entry",
                status(item),
            ]
            rows.append(row)
            index.append([link(collection(name), name), *row])
        history = [
            run_link(k)
            for k, r in runs.items()
            if any(e.partition(":")[0] == name for e in r["planned"])
        ]
        page(
            site,
            collection(name),
            name + " · Test history",
            "<p>Attempts that selected this collection: "
            + " ".join(history)
            + "</p>"
            + table(["Test history", "Path", snapshot_label], rows)
            + unresolved_observations(unpaired),
        )
    page(
        site,
        "tests.html",
        "Test index · All historical paths",
        table(["Collection", "Test history", "Path", snapshot_label], index)
        + unresolved_observations(
            (cid, catalog[cid], outputs[catalog[cid]["observed_run"]]["cases"][cid])
            for cids in unresolved.values() for cid in cids
        ),
    )
