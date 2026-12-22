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
from collections import defaultdict
from pathlib import Path

from . import store
from .compare import audit, collection_history, compare, counts

TEMPLATE = Path(__file__).with_name("dashboard.html")
LABEL = {
    "one_side": "单侧记录",
    "missing": "缺判决",
    "ambiguous": "名称歧义",
    "reason_changed": "诊断改变",
    "coverage": "解锁",
    "newly_exercised": "跳过后出现异常",
    "lost_coverage": "转为跳过",
    "now_skipped": "改判跳过，非通过",
    "recovered": "转通过",
    "regression_candidate": "疑似退化",
    "changed": "其他变化",
}


def md(value):
    text = html.escape(str(value), quote=False).replace("\n", " ").replace("\r", "")
    return re.sub(r"([\\`*|\[\]_])", r"\\\1", text)


def key(s):
    return re.sub("[^a-zA-Z0-9-]", "-", s)[:36] + "-" + hashlib.sha256(s.encode()).hexdigest()[:16]


def ps(rows):
    n = counts(rows)
    return (
        " / ".join(str(n.pop(x, 0)) for x in ("PASS", "FAIL", "SKIP"))
        + " / "
        + str(sum(n.values()))
    )


def summary(items):
    return " · ".join(f"{k} {v}" for k, v in items.items()) or "无"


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
    prev = f'<a href="{number - 1}.html">← 前页</a>' if number > 1 else ""
    nxt = f'<a href="{number + 1}.html">后页 →</a>' if more else ""
    write(
        pages / f"{number}.html",
        [
            '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            f"<title>{rid} · serial</title><style>body{{background:#122334;color:#d9e7ef;font:14px/1.55 monospace}}",
            "a{color:#62d0c0}div{white-space:pre-wrap;overflow-wrap:anywhere;scroll-margin-top:35vh}div a{display:inline-block;width:6ch;text-align:right;color:#85b6d1}",
            ":target{background:#ffee96;color:#16190a}:target a{color:#16556b}nav{background:#122334;position:sticky;top:0;padding:1em}</style>",
            f'<nav>{rid} · {prev} <a href="../serial.txt">原始串口</a> {nxt}</nav>',
            *lines,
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
        "[总览](README.md)",
        "",
        md(b["change"]["what"]),
        "",
        "为什么改：" + md(b["change"]["why"]),
        "",
        f"[修改原文](evidence/{b['id']}/changes.txt) · [环境与参数](evidence/{b['id']}/manifest.txt)",
        "",
        *["> " + md(w) for w in d["warnings"]],
        "",
        f"同身份入口 {d['paired']} · {summary(d['matched_counts'][0])} → {summary(d['matched_counts'][1])}",
        "",
        f"同名且唯一的可见子项 {d['paired_subs']} · {summary(d['matched_sub_counts'][0])} → {summary(d['matched_sub_counts'][1])}",
        "",
        "入口翻转：" + summary(d["entries"]),
        "",
        "子项翻转：" + summary(d["subs"]),
        "",
        "单侧、歧义和无判决不算翻转。原因由实验者填写，不由状态推断。",
        "",
        f"翻转待补证 {len(pending)} · 已引用 {len(cited)} · 引文不等于因果证明 · [审计清单](audit-{b['id']}.json)",
        "",
        "| 入口 / 子项 | 改前 | 改后 | 分类 | 解释 |",
        "|---|---|---|---|---|",
    ]
    for x in d["rows"]:
        name = x["entry"] + (" / " + x["name"] if x["name"] else "")
        old = link(a["id"], x["lines"][0], x["before"])
        new = link(b["id"], x["lines"][1], x["after"])
        key_pair = (x["entry"], x["name"])
        note = b["change"]["explanation"].get(x["entry"], "未归因")
        observed = b if x["entry"] in b["entries"] else a
        name = f"[{md(name)}](test-{key(x['entry'])}.md#{observed['id'].lower()})"
        if key_pair in pending:
            note = "待补证 · " + note
        elif key_pair in cited:
            note = "已引用 · " + note
        lines.append(f"| {name} | {old} | {new} | {LABEL[x['category']]} | {md(note)} |")
    if d["flag_changes"]:
        lines += ["", "## 覆盖标记变化", ""]
        for k, (old, new) in d["flag_changes"].items():
            lines.append(
                f"- [{md(k)}](test-{key(k)}.md)：{md(', '.join(old) or '—')} → {md(', '.join(new) or '—')}"
            )
    lines += [
        "",
        "## 最终 Kconfig 变化",
        "",
        *["- " + md(v) for v in b["config_diff"] or ["无变化"]],
    ]
    write(site / f"diff-{b['id']}.md", lines)
    return summary(d["entries"]), summary(d["subs"])


def entry_page(site, k, runs):
    # One history per identity; the Markdown subtest matrix is sparse by design.
    lines = [
        f"# {md(k)}",
        "",
        "[总览](README.md)",
        "",
        "子项列按 PASS / FAIL / SKIP / 其他。只列实际计划该入口的轮次，未调度不等于跳过。",
        "",
        "| 轮次 | 入口 | 子项 | 修改 | 解释或假设 | 证据限制 |",
        "|---|---|---|---|---|---|",
    ]
    sections = []
    for r, e in reversed(runs):
        rid, c = r["id"], r["change"]
        note = c["explanation"].get(k, "未单独归因")
        flags = ", ".join(e["flags"]) or ("无子项判决" if not e["subs"] else "—")
        lines.append(
            f"| [{rid}](#{rid.lower()}) | {link(rid, e['line'], e['status'])} | {ps(e['subs'])} | {md(c['what'])} | {md(note)} | {md(flags)} |"
        )
        sections += [
            "",
            f"## {rid}",
            "",
            f"[原串口](evidence/{rid}/serial.txt) · [配置](evidence/{rid}/config.txt) · [环境](evidence/{rid}/manifest.txt)",
            "",
            "目的：" + md(c["why"]),
            "",
            "入口诊断：" + md(e["reason"] or "—"),
            "",
        ]
        if r["base"]:
            sections += [f"[与 {r['base']} 的逐项变化](diff-{rid}.md)", ""]
        for note in r["reviews"]:
            if note["entry"] == k:
                refs = " ".join(link(rid, n) for n in note["lines"])
                sections += [
                    f"- {md(note['confidence'])} · {md(note['author'])} · {md(note.get('sub') or k)}：{md(note['reason'])} {refs}",
                    "",
                ]
        if e["subs"]:
            sections += ["| 子项 | 判决与原文 | 诊断 |", "|---|---|---|"]
            sections.extend(
                f"| {md(s['name'])} | {link(rid, s['line'], s['status'])} | {md(s['reason'])} |"
                for s in e["subs"]
            )
        else:
            sections.append("没有可识别的子项判决。")
    write(site / f"test-{key(k)}.md", lines + sections)


def track_flips(d, level, status):
    if status:
        return status
    if not d["paired" if level == "entries" else "paired_subs"]:
        return "无配对"
    return summary(d[level])


def collection_pages(site, runs):
    """Publish per-collection Markdown and compact summaries for offline navigation."""
    tracks = collection_history(runs)
    by_id = {r["id"]: r for r in runs}
    for col, track in tracks.items():
        slug = key(col)
        lines = [
            f"# {md(col)} · 改进历史",
            "",
            "[总览](README.md)",
            "",
            "按归档顺序，仅列调度过该集合的轮次。入口和子项分开统计，变化只比较登记基线上的共同身份。专项不回填全量。",
            "",
            "| 轮次 | 登记基线 | 计划 / 安装 | 修改 | 入口 | 可见子项 | 入口翻转 | 子项翻转 |",
            "|---|---|---|---|---|---|---|---|",
        ]
        details = []
        for i, point in enumerate(track, 1):
            rid, base, d = point["id"], point["base"], point["delta"]
            r = by_id[rid]
            change = r["change"]
            caution = (
                "未闭合 · 仅供观察"
                if not point["complete"]
                else "仅供观察"
                if d and not point["qualified"]
                else ""
            )
            status = (
                "起始记录"
                if not base
                else "基线未调度本集合"
                if not d
                else "无共同判决"
                if not d["paired"] and not d["paired_subs"]
                else ""
            )
            lines.append(
                f"| [{rid}](#r{i}) {caution} | {base or '—'} | {point['scheduled']} / {point['installed']} | {md(change['title'])} | {summary(point['entries'])} | {summary(point['subs'])} | {track_flips(d, 'entries', status)} | {track_flips(d, 'subs', status)} |"
            )
            details += [
                "",
                f"## R{i}",
                "",
                f"**{rid} · {md(change['title'])}** · {md(r['profile'])} · {md(r['at'])} · {caution or '入口闭合'}",
                "",
                f"[本轮入口](collection-{rid}-{slug}.md) · [修改原文](evidence/{rid}/changes.txt) · [配置](evidence/{rid}/config.txt) · [环境](evidence/{rid}/manifest.txt) · [串口](evidence/{rid}/serial.txt)",
                "",
                f"改动：{md(change['what'])}",
                "",
                f"动机：{md(change['why'])}",
                "",
            ]
            if not d:
                details.append(status)
                continue
            details.extend("> " + md(w) for w in d["warnings"])
            details += [
                "",
                f"{base} → {rid} · 共同入口 {d['paired']}：{summary(d['matched_counts'][0])} → {summary(d['matched_counts'][1])}",
                "",
                f"共同子项 {d['paired_subs']}：{summary(d['matched_sub_counts'][0])} → {summary(d['matched_sub_counts'][1])}",
                "",
            ]
            if d["rows"]:
                details += [
                    "| 入口 / 子项 | 改前 | 改后 | 分类 | 入口说明 |",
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
                    f"覆盖标记 · {md(k)}：{md(', '.join(before) or '—')} → {md(', '.join(after) or '—')}",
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
        "## 实验时间线",
        "",
        "按归档顺序。入口与子项计数均按 PASS / FAIL / SKIP / 其他。",
        "",
        "| 轮次 | 范围 | 入口 | 可见子项 | 改动与动机 | 相对基线的入口变化 | 子项变化 |",
        "|---|---|---|---|---|---|---|",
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
        timeline.append(
            f"| [{rid}](run-{rid}.md) | {r['scope']} · {'入口闭合' if r['complete'] else '未闭合'} | {ps(r['entries'].values())} | {ps(s for e in r['entries'].values() for s in e['subs'])} | {caption} · {md(c['why'])} | {de} | {ds} |"
        )
    for k, history in histories.items():
        entry_page(site, k, history)
    for r in runs:
        rid = r["id"]
        header = [
            f"# {rid} · " + md(r["change"]["title"]),
            "",
            "[实验时间线](README.md) · [交互浏览](index.html) · [入口 CSV](entries.csv) · [子项 CSV](subtests.csv)",
            "",
            " · ".join(md(r[k]) for k in ["at", "platform", "profile", "version", "scope"]),
            "",
            f"安装 {len(r['installed'])} · 计划 {len(r['entries'])} · {'入口闭合' if r['complete'] else '未闭合'}",
            "",
            "入口：" + summary(counts(r["entries"].values())),
            "",
            "可见子项：" + summary(counts(s for e in r["entries"].values() for s in e["subs"])),
            "",
            f"[环境](evidence/{rid}/manifest.txt) · [配置](evidence/{rid}/config.txt) · [串口](evidence/{rid}/serial.txt) · [改动](evidence/{rid}/changes.txt)",
            "",
            *["> " + md(v) for v in r["issues"] + r["caveats"]],
            "",
            "| 集合 | 安装 | 计划 | PASS | FAIL | SKIP | 其他 | 子项 P / F / S / 其他 |",
            "|---|---:|---:|---:|---:|---:|---:|---|",
        ]
        groups = defaultdict(list)
        for k in r["installed"]:
            groups[k.split(":")[0]].append(k)
        for col in r["collections"]:
            subset = groups[col]
            chosen = [r["entries"][k] for k in subset if k in r["entries"]]
            target = f"collection-{rid}-{key(col)}.md"
            header.append(
                f"| [{md(col)}]({target}) | {len(subset)} | {len(chosen)} | {ps(chosen).replace(' / ', ' | ')} | {ps(s for x in chosen for s in x['subs'])} |"
            )
            detail = [
                f"# {md(col)} · {rid}",
                "",
                f"[本轮](run-{rid}.md) · [总览](README.md)"
                + (f" · [本集合改进历史](history-{key(col)}.md)" if col in data["tracks"] else ""),
                "",
                "| 测试入口与历史 | 判决 | 子项 P / F / S / 其他 | 诊断 | 本轮解释 |",
                "|---|---|---|---|---|",
            ]
            for k in subset:
                e = r["entries"].get(k)
                if e is None:
                    detail.append(f"| {md(k)} | 未调度 | — | — | — |")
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
                "最近一次入口闭合的默认全量"
                if data["current"]
                else "暂无合格全量，以下仅为最近归档"
            )
            write(
                site / "README.md",
                [f"> {note}。全量仅指该实验的安装清单。", ""] + header + [""] + timeline,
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
