"""Build a self-contained read model. No data flows from a report to a run."""

import csv
import gzip
import hashlib
import html
import json
import os
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from . import store
from .compare import MISSING, audit, collection_history, compare, counts

TEMPLATE = Path(__file__).with_name("dashboard.html")
LABEL = {
    "one_side": "One-sided observation",
    "missing": "Missing verdict",
    "ambiguous": "Ambiguous name",
    "reason_changed": "Diagnostic changed",
    "coverage": "SKIP → PASS (coverage)",
    "newly_exercised": "No longer skipped",
    "lost_coverage": "PASS → SKIP",
    "now_skipped": "Now skipped, not passing",
    "recovered": "Now passing",
    "regression_candidate": "Possible regression",
    "changed": "Other change",
}

# Localize known authored text in the read model only, never in evidence exports.
DISPLAY_TEXT = {
    "KernelCI 安装清单全量，不含上游未注册测试。原版 runner -o 25；多台隔离 QEMU 按计划顺序拼接原始串口。": (
        "Full runs cover the installed KernelCI registry, not unregistered upstream tests. "
        "The stock runner uses -o 25; raw serial output from isolated QEMU guests is joined in plan order."
    ),
    "未记录": "Not recorded",
}
INPUT_CHANGES = {
    "platform": "Platform changed",
    "profile": "Profile changed",
    "inventory_changed": "Inventory changed",
    "test_definition": "Test package changed",
}


def display_metadata(run):
    out = dict(run, caveats=[DISPLAY_TEXT.get(s, s) for s in run["caveats"]])
    if "notice" in run:
        out["notice"] = DISPLAY_TEXT.get(run["notice"], run["notice"])
    out["change"] = dict(run["change"])
    for k in ("title", "what", "why"):
        out["change"][k] = DISPLAY_TEXT.get(run["change"][k], run["change"][k])
    return out


def attempts(runs):
    """Score only the entry plan of each attempt, never an audit cohort or child totals."""
    points = {}
    previous = None
    previous_inventory = set()
    for run in runs:
        numbers = Counter()
        for key in run["planned"]:
            entry = run["entries"][key]
            if "ambiguous_top" in entry["flags"]:
                status = "AMBIGUOUS"
            elif entry["status"] in MISSING:
                status = "UNOBSERVED"
            else:
                status = entry["status"]
            numbers[status] += 1
        total = len(run["planned"])
        missing = numbers["UNOBSERVED"] + numbers["AMBIGUOUS"]
        observed = total - missing
        changes = []
        inventory = set(run["installed"])
        if previous:
            changes.extend(key for key in ("platform", "profile") if run[key] != previous[key])
            if inventory != previous_inventory:
                changes.append("inventory_changed")
            expected, old_expected = run["env"]["tests"], previous["env"]["tests"]
            actual = (run.get("observed") or {}).get("tests", expected)
            old_actual = (previous.get("observed") or {}).get("tests", old_expected)
            if (expected, actual) != (old_expected, old_actual):
                changes.append("test_definition")
        rid = run["id"]
        scope = run["scope"]
        points[rid] = dict(
            run_id=rid,
            version=run["version"],
            scope=scope,
            platform=run["platform"],
            profile=run["profile"],
            complete=run["complete"],
            counts=dict(numbers),
            requested=run.get("requested_scope", "full" if scope == "full" else run["planned"]),
            execution_status=run.get("execution_status", "completed" if run["complete"] else "incomplete"),
            denominator=total,
            installed=len(inventory),
            missing=missing,
            observed=observed,
            pass_rate=round(100 * numbers["PASS"] / total, 2) if observed else None,
            changes_since_previous=changes,
        )
        previous, previous_inventory = run, inventory
    return points


def md(value):
    text = html.escape(str(value), quote=False).replace("\n", " ").replace("\r", "")
    return re.sub(r"([\\`*|\[\]_])", r"\\\1", text)


def key(s):
    return re.sub("[^a-zA-Z0-9-]", "-", s)[:36] + "-" + hashlib.sha256(s.encode()).hexdigest()[:16]


def number_cells(numbers):
    primary = ("PASS", "FAIL", "SKIP")
    other = sum(v for k, v in numbers.items() if k not in primary)
    return " | ".join(str(n) for n in (*(numbers.get(k, 0) for k in primary), other))


def ps(rows):
    return number_cells(counts(rows))


def summary(items):
    return " · ".join(f"{k} {v}" for k, v in items.items()) or "None"


def link(rid, line, text=None):
    if not line:
        return md(text or "—")
    return f"[{md(text or f'L{line}')}](evidence/{rid}/lines/{(line - 1) // 1000 + 1}.html#L{line})"


def write(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf8")


def evidence(source, dest, r):
    pages = dest / "lines"
    pages.mkdir(parents=True)
    for src, target in [
        ("config.txt", "config.txt"),
        ("changes.txt", "changes.txt"),
        ("manifest.json", "manifest.txt"),
        ("seal.json", "seal.txt"),
    ]:
        shutil.copyfile(source / src, dest / target)
    with (
        gzip.GzipFile(str(source / "serial.txt.gz"), "rb") as src,
        (dest / "serial.txt").open("wb") as full,
    ):
        lines = []
        number = 1
        for n, raw in enumerate(src, 1):
            full.write(raw)
            line = html.escape(raw.decode("utf8", "replace").rstrip("\r\n"))
            lines.append(f'<div id="L{n}"><a href="#L{n}">{n}</a> {line}</div>')
            if len(lines) == 1000:
                line_page(pages, number, lines, r["id"], bool(src.peek(1)))
                number += 1
                lines = []
        if lines:
            line_page(pages, number, lines, r["id"], False)
    store.check(
        store.digest(dest / "serial.txt") == r["actual_serial_sha256"],
        "serial export mismatch",
    )


def line_page(pages, number, lines, rid, more):
    prev = f'<a href="{number - 1}.html">← Previous page</a>' if number > 1 else ""
    nxt = f'<a href="{number + 1}.html">Next page →</a>' if more else ""
    write(
        pages / f"{number}.html",
        [
            '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            f"<title>{rid} · serial</title><style>body{{background:#122334;color:#d9e7ef;font:14px/1.55 monospace}}",
            "a{color:#62d0c0}div{white-space:pre-wrap;overflow-wrap:anywhere;scroll-margin-top:35vh}div a{display:inline-block;width:6ch;text-align:right;color:#85b6d1}",
            ":target{background:#ffee96;color:#16190a}:target a{color:#16556b}nav{background:#122334;position:sticky;top:0;padding:1em}</style>",
            f'<nav>{rid} · {prev} <a href="../serial.txt">Raw serial log</a> {nxt}</nav>',
            *lines,
            "</html>",
        ],
    )


def comparison(site, a, b):
    d = compare(a, b)
    d["config_diff"] = b["config_diff"]
    review = audit(a, b, d)
    pending = {(x["entry"], x["name"]) for x in review["pending"]}
    cited = {(x["entry"], x["name"]) for x in review["cited"]}
    store.save(site / f"audit-{b['id']}.json", review)
    store.save(site / f"diff-{b['id']}.json", d)
    lines = [
        f"# {a['id']} → {b['id']} · {md(b['change']['title'])}",
        "",
        "[Overview](README.md)",
        "",
        md(b["change"]["what"]),
        "",
        "Intent: " + md(b["change"]["why"]),
        "",
        f"[Original changes](evidence/{b['id']}/changes.txt) · [Environment and parameters](evidence/{b['id']}/manifest.txt)",
        "",
        *["> " + md(w) for w in d["warnings"]],
        "",
        f"Matched entries: {d['paired']} · {summary(d['matched_counts'][0])} → {summary(d['matched_counts'][1])}",
        "",
        f"Matched unique children: {d['paired_subs']} · {summary(d['matched_sub_counts'][0])} → {summary(d['matched_sub_counts'][1])}",
        "",
        "Entry flips: " + summary(d["entries"]),
        "",
        "Child flips: " + summary(d["subs"]),
        "",
        "One-sided, ambiguous and missing verdicts are not flips. Explanations are authored, not inferred from status.",
        "",
        f"Flips needing evidence: {len(pending)} · Cited: {len(cited)} · Citations do not prove causation · [Audit](audit-{b['id']}.json)",
        "",
        "| Entry / Child | Before | After | Category | Explanation |",
        "|---|---|---|---|---|",
    ]
    for x in d["rows"]:
        name = x["entry"] + (" / " + x["name"] if x["name"] else "")
        old = link(a["id"], x["lines"][0], x["before"])
        new = link(b["id"], x["lines"][1], x["after"])
        key_pair = (x["entry"], x["name"])
        note = b["change"]["explanation"].get(x["entry"], "Not attributed")
        observed = b if x["entry"] in b["entries"] else a
        name = f"[{md(name)}](test-{key(x['entry'])}.md#{observed['id'].lower()})"
        if key_pair in pending:
            note = "Needs evidence · " + note
        elif key_pair in cited:
            note = "Cited · " + note
        lines.append(f"| {name} | {old} | {new} | {LABEL[x['category']]} | {md(note)} |")
    if d["flag_changes"]:
        lines += ["", "## Coverage flag changes", ""]
        for k, (old, new) in d["flag_changes"].items():
            lines.append(
                f"- [{md(k)}](test-{key(k)}.md): {md(', '.join(old) or '—')} → {md(', '.join(new) or '—')}"
            )
    lines += [
        "",
        "## Effective Kconfig changes",
        "",
        *["- " + md(v) for v in b["config_diff"] or ["No changes"]],
    ]
    write(site / f"diff-{b['id']}.md", lines)
    return summary(d["entries"]), summary(d["subs"])


def entry_page(site, k, runs):
    latest, entry = runs[-1]
    rid = latest["id"]
    seen = entry["status"] not in MISSING and "ambiguous_top" not in entry["flags"]
    verdict = ps([entry] if seen else [])
    children = ps(entry["subs"])
    # One history per identity; the Markdown subtest matrix is sparse by design.
    lines = [
        f"# {md(k)}",
        "",
        "[Overview](README.md)",
        "",
        "## Latest selected attempt",
        "",
        f"[{rid}](run-{rid}.md) · {md(latest['version'])} · {latest['scope'].title()} · {'Complete' if latest['complete'] else 'Incomplete'}",
        "",
        "| Level | PASS | FAIL | SKIP | Other |",
        "|---|---:|---:|---:|---:|",
        f"| Entry verdict | {verdict} |",
        f"| Observed children | {children} |",
        "",
        link(rid, entry["line"], "Verdict line") + " · " + f"[Raw serial log for {rid}](evidence/{rid}/serial.txt)"
        if seen else f"No usable verdict for this entry. Earlier observations are not substituted. [Raw serial log for {rid}](evidence/{rid}/serial.txt)",
        "",
        "## Entry history",
        "",
        "Only attempts that selected this entry are shown. Unscheduled does not mean skipped. Child counts include visible verdicts only.",
        "",
        "| Attempt | Entry verdict | Child PASS | Child FAIL | Child SKIP | Child Other | Change | Explanation or hypothesis | Evidence limits |",
        "|---|---|---:|---:|---:|---:|---|---|---|",
    ]
    sections = []
    for r, e in reversed(runs):
        rid, c = r["id"], r["change"]
        note = c["explanation"].get(k, "Not attributed separately")
        flags = ", ".join(e["flags"]) or ("No child verdicts" if not e["subs"] else "—")
        lines.append(
            f"| [{rid}](#{rid.lower()}) | {link(rid, e['line'], e['status'])} | {ps(e['subs'])} | {md(c['what'])} | {md(note)} | {md(flags)} |"
        )
        sections += [
            "",
            f"## {rid}",
            "",
            f"[Raw serial log](evidence/{rid}/serial.txt) · [Config](evidence/{rid}/config.txt) · [Environment](evidence/{rid}/manifest.txt)",
            "",
            "Intent: " + md(c["why"]),
            "",
            "Entry diagnostic: " + md(e["reason"] or "—"),
            "",
        ]
        if r["base"]:
            sections += [f"[Changes against {r['base']}](diff-{rid}.md)", ""]
        for note in r["reviews"]:
            if note["entry"] == k:
                refs = " ".join(link(rid, n) for n in note["lines"])
                sections += [
                    f"- {md(note['confidence'])} · {md(note['author'])} · {md(note.get('sub') or k)}: {md(note['reason'])} {refs}",
                    "",
                ]
        if e["subs"]:
            sections += ["| Child | Verdict and source | Diagnostic |", "|---|---|---|"]
            sections.extend(
                f"| {md(s['name'])} | {link(rid, s['line'], s['status'])} | {md(s['reason'])} |"
                for s in e["subs"]
            )
        else:
            sections.append("No recognizable child verdicts.")
    write(site / f"test-{key(k)}.md", lines + sections)


def track_flips(d, level, status):
    if status:
        return status
    if not d["paired" if level == "entries" else "paired_subs"]:
        return "No matched verdicts"
    return summary(d[level])


def collection_pages(site, runs):
    """Publish per-collection Markdown and compact summaries for offline navigation."""
    tracks = collection_history(runs)
    by_id = {r["id"]: r for r in runs}
    for col, track in tracks.items():
        slug = key(col)
        lines = [
            f"# {md(col)} · Collection history",
            "",
            "[Overview](README.md)",
            "",
            "Archive order. Only attempts that selected this collection are shown. Entry and child counts are separate. Changes use matched identities in the registered baseline. Targeted runs do not backfill full runs.",
            "",
            "| Attempt | Registered baseline | Planned | Installed | Change | Entry PASS | Entry FAIL | Entry SKIP | Entry Other | Child PASS | Child FAIL | Child SKIP | Child Other | Entry flips | Child flips |",
            "|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|",
        ]
        details = []
        for i, point in enumerate(track, 1):
            rid, base, d = point["id"], point["base"], point["delta"]
            r = by_id[rid]
            change = r["change"]
            caution = (
                "Incomplete · Observation only"
                if not point["complete"]
                else "Observation only"
                if d and not point["qualified"]
                else ""
            )
            status = (
                "First observation"
                if not base
                else "Baseline did not select this collection"
                if not d
                else "No shared verdicts"
                if not d["paired"] and not d["paired_subs"]
                else ""
            )
            lines.append(
                f"| [{rid}](#r{i}) {caution} | {base or '—'} | {point['scheduled']} | {point['installed']} | {md(change['title'])} | {number_cells(point['entries'])} | {number_cells(point['subs'])} | {track_flips(d, 'entries', status)} | {track_flips(d, 'subs', status)} |"
            )
            details += [
                "",
                f"## R{i}",
                "",
                f"**{rid} · {md(change['title'])}** · {md(r['profile'])} · {md(r['at'])} · {caution or 'Complete'}",
                "",
                f"[Selected entries](collection-{rid}-{slug}.md) · [Original changes](evidence/{rid}/changes.txt) · [Config](evidence/{rid}/config.txt) · [Environment](evidence/{rid}/manifest.txt) · [Raw serial log](evidence/{rid}/serial.txt)",
                "",
                f"Change: {md(change['what'])}",
                "",
                f"Intent: {md(change['why'])}",
                "",
            ]
            if not d:
                details.append(status)
                continue
            details.extend("> " + md(w) for w in d["warnings"])
            details += [
                "",
                f"{base} → {rid} · Matched entries: {d['paired']} · {summary(d['matched_counts'][0])} → {summary(d['matched_counts'][1])}",
                "",
                f"Matched children: {d['paired_subs']} · {summary(d['matched_sub_counts'][0])} → {summary(d['matched_sub_counts'][1])}",
                "",
            ]
            if d["rows"]:
                details += [
                    "| Entry / Child | Before | After | Category | Entry notes |",
                    "|---|---|---|---|---|",
                ]
            for x in d["rows"]:
                k = x["entry"]
                name = k + (" / " + x["name"] if x["name"] else "")
                old = link(base, x["lines"][0], x["before"])
                new = link(rid, x["lines"][1], x["after"])
                note = change["explanation"].get(k, "—")
                details.append(
                    f"| [{md(name)}](test-{key(k)}.md) | {old} | {new} | {LABEL[x['category']]} | {md(note)} |"
                )
            for k, (before, after) in d["flag_changes"].items():
                details += [
                    "",
                    f"Coverage flags · {md(k)}: {md(', '.join(before) or '—')} → {md(', '.join(after) or '—')}",
                ]
            # Keep observations once in the dashboard; diff rows are derived on demand.
            point["delta"] = {
                k: d[k]
                for k in (
                    "entries",
                    "subs",
                    "paired",
                    "paired_subs",
                    "matched_counts",
                    "matched_sub_counts",
                )
            }
            point["delta"]["differences"] = len(d["rows"]) + len(d["flag_changes"])
        write(site / f"history-{slug}.md", lines + details)
    return tracks


def markdown(site, data):
    runs = data["runs"]
    by_id = {r["id"]: r for r in runs}
    focus = by_id.get(data["current"], runs[-1])
    timeline = [
        "## Pass rate by attempt",
        "",
        "Archive order. Each rate is observed PASS divided by that attempt's planned entry total. Targeted rates are not full-suite results. N/A means no usable entry verdicts; missing verdicts do not shrink the denominator.",
        "",
        "| Attempt | Version | Scope | Evidence | PASS | Planned | Installed | Missing | Pass rate | Input changes from prior attempt | Change and intent | Entry flips vs. baseline | Child flips vs. baseline |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---|---|---|---|",
    ]
    histories = defaultdict(list)
    for r in runs:
        rid, c = r["id"], r["change"]
        for k, e in r["entries"].items():
            histories[k].append((r, e))
        caption = md(c["title"])
        de = ds = "—"
        if r["base"]:
            de, ds = comparison(site, by_id[r["base"]], r)
            caption = f"[{caption}](diff-{rid}.md)"
        p = data["attempts"][rid]
        rate = f"{p['pass_rate']:.2f}%" if p["pass_rate"] is not None else "N/A"
        evidence_status = "Complete" if p["complete"] and not p["missing"] else "Incomplete"
        input_changes = ", ".join(INPUT_CHANGES[k] for k in p["changes_since_previous"]) or "—"
        timeline.append(
            f"| [{rid}](run-{rid}.md) | {md(r['version'])} | {r['scope'].title()} | {evidence_status} | {p['counts'].get('PASS', 0)} | {p['denominator']} | {p['installed']} | {p['missing']} | {rate} | {input_changes} | {caption} · {md(c['why'])} | {de} | {ds} |"
        )
    for k, history in histories.items():
        entry_page(site, k, history)
    for r in runs:
        rid = r["id"]
        header = [
            f"# {rid} · " + md(r["change"]["title"]),
            "",
            "[Timeline](README.md) · [Interactive dashboard](index.html) · [Entry CSV](entries.csv) · [Child CSV](subtests.csv)",
            "",
            " · ".join(md(r[k]) for k in ["at", "platform", "profile", "version", "scope"]),
            "",
            f"Installed: {len(r['installed'])} · Planned: {len(r['planned'])} · {'Complete' if r['complete'] else 'Incomplete'}",
            "",
            "Entries: " + summary(counts(r["entries"].values())),
            "",
            "Observed children: " + summary(counts(s for e in r["entries"].values() for s in e["subs"])),
            "",
            f"[Environment](evidence/{rid}/manifest.txt) · [Config](evidence/{rid}/config.txt) · [Raw serial log](evidence/{rid}/serial.txt) · [Original changes](evidence/{rid}/changes.txt)",
            "",
            *["> " + md(v) for v in r["issues"] + r["caveats"]],
            "",
            "| Collection | Installed | Planned | Entry PASS | Entry FAIL | Entry SKIP | Entry Other | Child PASS | Child FAIL | Child SKIP | Child Other |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        groups = defaultdict(list)
        for k in r["installed"]:
            groups[k.split(":")[0]].append(k)
        for col in r["collections"]:
            subset = groups[col]
            chosen = [r["entries"][k] for k in subset if k in r["entries"]]
            target = f"collection-{rid}-{key(col)}.md"
            header.append(
                f"| [{md(col)}]({target}) | {len(subset)} | {len(chosen)} | {ps(chosen)} | {ps(s for x in chosen for s in x['subs'])} |"
            )
            detail = [
                f"# {md(col)} · {rid}",
                "",
                f"[Attempt](run-{rid}.md) · [Overview](README.md)"
                + (f" · [Collection history](history-{key(col)}.md)" if col in data["tracks"] else ""),
                "",
                "| Entry history | Verdict | Child PASS | Child FAIL | Child SKIP | Child Other | Diagnostic | Attempt notes |",
                "|---|---|---:|---:|---:|---:|---|---|",
            ]
            for k in subset:
                e = r["entries"].get(k)
                if e is None:
                    detail.append(f"| {md(k)} | Not selected | 0 | 0 | 0 | 0 | — | — |")
                    continue
                why = r["change"]["explanation"].get(k, "—")
                diag = "; ".join(filter(None, [e["reason"], *e["flags"]]))
                detail.append(
                    f"| [{md(k)}](test-{key(k)}.md#{rid.lower()}) | {link(rid, e['line'], e['status'])} | {ps(e['subs'])} | {md(diag)} | {md(why)} |"
                )
            write(site / target, detail)
        write(site / f"run-{rid}.md", header)
        if r is focus:
            note = (
                "Latest complete full run on the default profile"
                if data["current"]
                else "No eligible full run; showing the latest archived attempt instead"
            )
            write(
                site / "README.md",
                [f"> {note}. Full runs cover the attempt's installed registry.", ""] + header + [""] + timeline,
            )


def spreadsheet(cell):
    if isinstance(cell, str) and cell.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + cell
    return cell


def export(site, runs):
    for children in (False, True):
        name = "subtests.csv" if children else "entries.csv"
        with (site / name).open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(
                [
                    "run",
                    "version",
                    "profile",
                    "entry",
                    "subtest",
                    "status",
                    "line",
                    "diagnostic",
                    "flags",
                    "what",
                    "why",
                    "explanation",
                ]
            )
            for r in runs:
                c = r["change"]
                for k, e in r["entries"].items():
                    for x in e["subs"] if children else [e]:
                        writer.writerow(
                            map(
                                spreadsheet,
                                [
                                    r["id"],
                                    r["version"],
                                    r["profile"],
                                    k,
                                    x.get("name"),
                                    x["status"],
                                    x["line"],
                                    x["reason"],
                                    ",".join(e["flags"]),
                                    c["what"],
                                    c["why"],
                                    c["explanation"].get(k),
                                ],
                            )
                        )


def build(root, site):
    data = store.load(root)
    store.check(data["runs"], "no runs")
    data["processor"] = {
        name: store.digest(TEMPLATE.with_name(name))
        for name in (
            "serial.py",
            "_serial_compat.py",
            "_kunit_parser.py",
            "kunit_printer.py",
            "store.py",
            "compare.py",
            "report.py",
            "__main__.py",
            "dashboard.html",
        )
    }
    for r in data["runs"]:
        evidence(root / "runs" / r["id"], site / "evidence" / r["id"], r)
    data["runs"] = [display_metadata(run) for run in data["runs"]]
    data["attempts"] = attempts(data["runs"])
    data["tracks"] = collection_pages(site, data["runs"])
    markdown(site, data)
    export(site, data["runs"])
    store.save(site / "ledger.json", data)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace(
        "<", r"\u003c"
    )
    page = TEMPLATE.read_text().replace("__LEDGER_JSON__", payload)
    (site / "index.html").write_text(page, encoding="utf8")
    return data


def snapshot(root, dest, baseline):
    if baseline is None:
        return build(root, dest)
    from . import campaign

    return campaign.build(root, dest, baseline=baseline)


def publish(root, *, baseline=None):
    with store.lock(root):
        name = "history" if baseline is not None else "site"
        latest = root / name
        store.check(
            not latest.exists() or latest.is_symlink(),
            "site must be managed by ksledger",
        )
        versions = root / ".reports"
        versions.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=versions) as tmp:
            stage = Path(tmp) / "site"
            stage.mkdir()
            snapshot(root, stage, baseline)
            dest = versions / (name + "-snapshot-" + Path(tmp).name)
            stage.rename(dest)
            tmp_link = Path(tmp) / "next"
            tmp_link.symlink_to(dest.relative_to(root))
            old = latest.resolve() if latest.is_symlink() else None
            os.replace(tmp_link, latest)
            if (
                old
                and old.parent == versions.resolve()
                and old.name.startswith(name + "-snapshot-")
                and old.is_dir()
            ):
                shutil.rmtree(old)
    return latest


def verify(root, target=None, *, baseline=None):
    with store.lock(root, exclusive=False), tempfile.TemporaryDirectory() as tmp:
        expected = Path(tmp)
        data = snapshot(root, expected, baseline)
        site = target or root / ("history" if baseline is not None else "site")

        def files(directory):
            return {p.relative_to(directory) for p in directory.rglob("*") if p.is_file()}

        wanted = files(expected)
        missing = wanted ^ files(site)
        store.check(not missing, f"snapshot file set mismatch: {sorted(missing)[:3]}")
        for path in sorted(wanted):
            store.check(
                store.digest(expected / path) == store.digest(site / path),
                f"stale or altered: {path}",
            )
        return {
            "runs": len(data["runs"]),
            "current": data["current"],
            "files": len(wanted),
            "head": data["head"],
        }
