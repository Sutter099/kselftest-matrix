"""Static audit pages. No client-side statistics or external resources."""

import shutil
from collections import defaultdict
from html import escape
from pathlib import Path

from . import store
from .campaign import identity, lookup
from .report import key

LABELS = {
    "recovered": "非跳过转 PASS",
    "coverage": "SKIP → PASS",
    "regression_candidate": "回归候选",
    "lost_coverage": "PASS → SKIP",
    "now_skipped": "转为跳过",
    "newly_exercised": "从跳过转出",
    "unchanged": "不变",
    "changed": "其他变化",
    "scope": "范围不同",
    "ambiguous": "路径不唯一",
    "unobserved": "缺少判决",
    "reason_changed": "原因变化",
    "flags_changed": "覆盖标记变化",
    "definition_changed": "测试层级变化",
    "targeted": "局部",
    "coverage_gap": "覆盖不全",
    "inventory_changed": "清单变化",
    "test_definition": "测试包变化",
    "before_baseline": "基线之前",
    "platform": "平台不同",
    "profile": "口径不同",
    "incomplete": "证据未闭合",
    "possible_rename_unpaired": "存在一侧消失、另一侧新增的路径，可能改名，未配对",
}


def link(url, text):
    return f'<a href="{escape(url)}">{escape(text)}</a>'


def run_link(rid):
    return link(f"run-{rid}.html", rid) if rid else "—"


def case_link(cid):
    return link(f"case-{key(cid)}.html", cid)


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
    nav = '<header><nav><b>RISC-V\u3000/\u3000kselftest</b><a href="index.html">总览</a><a href="runs.html">修改记录</a><a href="tests.html">Test 索引</a><a href="overview.json">概览 JSON</a></nav></header>'
    title = escape(title)
    (site / file).write_text(
        f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} · ksledger</title><link rel="stylesheet" href="history.css">{nav}<main><h1>{title}</h1>{body}<footer>本次修改后观察到的变化不代表因果。判决来自归档串口；未观测不等于跳过。</footer></main></html>',
        encoding="utf8",
    )


def chart(o):
    ids = o["trend"]
    total = o["denominator"]
    width = max(660, len(ids) * 124)
    points = []
    anchors = []
    grid = []
    for percent in (0, 50, 100):
        y = 133 - percent
        grid.append(
            f'<text x="0" y="{y + 5}">{percent}%</text><path stroke="#dae6ed" d="M48 {y} H{width}"/>'
        )
    for n, rid in enumerate(ids):
        count = o["runs"][rid]["counts"].get("PASS", 0)
        x = round(104 + (width - 188) * n / max(1, len(ids) - 1), 2) if len(ids) > 1 else width // 2
        y = round(133 - 100 * count / total, 2)
        points.append(f"{x},{y}")
        label = rid if len(rid) < 15 else rid[:12] + "…"
        anchors.append(
            f'<a href="run-{rid}.html"><title>{rid} · PASS {count}/{total}</title><g text-anchor="middle"><circle cx="{x}" cy="{y}" r="6" stroke="white" stroke-width="2" fill="#007861"/><text x="{x}" y="{round(y - 11, 2)}">{count}/{total}</text><text x="{x}" y="157" fill="#006686">{label}</text></g></a>'
        )
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 168" style="min-width:{max(320, len(ids) * 100)}px" aria-label="固定测试集通过率">{"".join(grid)}<polyline points="{" ".join(points)}" fill="none" stroke="#008370" stroke-width="3"/>{"".join(anchors)}</svg>'


def counts(numbers):
    return " ".join(
        f'<i class="{s}">{s} {numbers.get(s, 0)}</i>'
        for s in dict.fromkeys(["PASS", "FAIL", "SKIP", *numbers])
    )


def status(item):
    s = item["status"]
    text = f'<i class="{s}">{s}</i>'
    if e := item["evidence"]:
        folder = e["file"].rsplit("/", 1)[0]
        n = e["end"]
        text += link(f"{folder}/lines/{(n - 1) // 1000 + 1}.html#L{n}", f"L{n}")
    if item["reason"]:
        text += "<small>" + escape(item["reason"]) + "</small>"
    for obs in item.get("observations", []):
        text += "<br>" + status(obs)
    if item.get("flags"):
        text += "<small>" + labels(item["flags"]) + "</small>"
    return text


def overview(site, o, runs):
    a, b, last = o["baseline"], o["latest_comparable"], o["latest_attempt"]
    points = o["runs"]

    def score(k):
        return f"{points[k]['counts'].get('PASS', 0)}/{o['denominator']}"

    def scope(k):
        p = points[k]
        name = p["requested"]
        return (
            "全量"
            if p["scope"] == "full"
            else "局部 · " + escape(name if isinstance(name, str) else ", ".join(name))
        )

    def summary(kind):
        return len(o["summary"].get(kind, []))

    svg = chart(o)
    (site / "trend.svg").write_text(svg, encoding="utf8")
    body = f'<div class="row"><span>{escape(o["platform"])} · {escape(o["profile"])}　基线 {run_link(a)} → 最新可比 {run_link(b)} · {escape(runs[b]["version"])}</span><span>最新尝试 {run_link(last)}　{scope(last)}　{points[last]["execution_status"]}</span></div>'
    body += f'<section><div class="row"><strong>PASS　{score(a)} → {score(b)}</strong><b>{o["delta_pp"]:+.2f} 个百分点</b><span>非跳过转 PASS {summary("recovered")}　SKIP → PASS {summary("coverage")}　回归候选 {summary("regression_candidate")}　PASS → SKIP {summary("lost_coverage")}　缺失 {points[b]["missing"]}</span></div>'
    body += f'<div class="plot">{svg}</div><p class="muted">分母固定为基线安装清单的 {o["denominator"]} 个注册入口，含 SKIP 和缺失，不叠加子项。仅连接同平台、同口径、同测试包且入口完整的全量轮次。横轴为归档顺序。</p>'
    if a != b:
        body += link(f"run-{b}.html#vs-{a}", "查看基线对比 →")
    body += "</section>"
    if runs[b].get("notice"):
        body += '<p class="muted">' + escape(runs[b]["notice"]) + "</p>"
    body += f"<h2>当前 Collection · {run_link(b)}</h2>"
    body += table(
        ["序号", "类别名称", "入口统计", "详情"],
        [
            (i, escape(name), counts(g["counts"]), link(collection(name), "详情 →"))
            for i, (name, g) in enumerate(o["collections"].items(), 1)
        ],
    )

    def row(k):
        p = points[k]
        return [
            run_link(k),
            escape(runs[k]["change"]["title"]),
            scope(k),
            p["execution_status"],
            p["missing"],
            labels(p["excluded"]) or "主趋势",
        ]

    excluded = [row(k) for k in reversed(points) if points[k]["excluded"]]
    pending = [(run_link(k), case_link(c)) for k, p in points.items() for c in p["pending"]]
    if pending:
        body += "<h2>仅局部观察到转 PASS · 未在派生全量中复见</h2>" + table(
            ["尝试", "入口或子项"], pending
        )
    headers = ["轮次", "修改", "范围", "执行", "缺失", "可比性"]
    if excluded:
        body += "<h2>不进入主趋势</h2>" + table(headers, excluded)
    page(site, "index.html", "固定测试集 · 通过趋势", body)
    page(
        site,
        "runs.html",
        "修改记录",
        table(
            [*headers, "对照", "派生自"],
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
        desc = "不可比较 · " + labels([kind])
    else:
        desc = "不可比较 · 仅供观察"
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

    headers = (pair["base_run"], pair["head_run"], "观察到的变化")
    rows = []
    for cid in planned:
        if cid in entries:
            rows.append(change_cells(entries[cid]))
        else:
            current = result["cases"][cid]
            before = lookup(base, current, cid)
            rows.append([case_link(cid), status(before), status(current), "未观察到变化"])
    active = table(["本轮调度入口", *headers], rows)
    if sub_changes:
        active += table(["所选入口的子项变化", *headers], map(change_cells, sub_changes))
    excluded = (
        details(
            f"范围外的对照项 · {len(outside)} 条",
            table(["入口或子项", *headers], map(change_cells, outside)),
        )
        if outside
        else ""
    )
    return active, excluded


def run_page(site, r, outputs, diffs, related):
    rid = r["id"]
    result = outputs[rid]
    targeted = r["scope"] == "targeted"
    planned = dict.fromkeys(map(identity, result["planned"])) if targeted else None
    change = r["change"]
    folder = f"evidence/{rid}/"
    files = [
        ("manifest.txt", "Manifest"),
        ("changes.txt", "修改原文"),
        ("serial.txt", "原始串口"),
        ("seal.txt", "封存摘要"),
    ]
    if r["actual_config_sha256"]:
        files.append(("config.txt", "生效 .config"))
    files.extend(
        (name if name.endswith(".txt") else name + ".txt", name) for name in r.get("extras", [])
    )
    body = f"<p>{escape(r['at'])} · {escape(r['platform'])} · {escape(r['version'])} · {escape(r['profile'])} · 采集状态：{result['execution_status']}</p>"
    if targeted:
        outside = sum(row["status"] == "OUT_OF_SCOPE" for row in result["cases"].values())
        body += f'<p class="muted">局部验证 · 调度 {len(planned)} 个入口 · {outside} 个固定入口不在本轮范围 · 不进入全量趋势。</p>'
    body += f"<section><b>{escape(change['kind'])}　{escape(change['what'])}</b><p>意图：{escape(change['why'])}</p><p>派生自 {run_link(r.get('parent_run_id'))}　登记对照 {run_link(r['base'])}　关联尝试：{' '.join(run_link(k) for k in related) or '—'}</p>"
    body += (
        f"<p>本轮计划 {len(r['planned'])} · {r['scope']}　"
        + link(f"runs/{rid}/results.json", "results.json")
        + "</p>"
    )
    body += "<p>" + " ".join(link(folder + f, t) for f, t in files) + "</p>"
    notes = {**change.get("explanation", {}), **r.get("config_reasons", {})}
    if notes:
        body += details(
            "目标与配置说明",
            table(["目标", "说明"], [[escape(k), escape(v)] for k, v in notes.items()]),
        )
    body += "</section>"
    if result["issues"]:
        body += '<p class="warn">未闭合 · 仅供观察：' + labels(result["issues"]) + "</p>"
    if result["warnings"] or r["caveats"]:
        body += details(
            "证据限制与解析告警",
            "<p>" + labels(r["caveats"] + result["warnings"]) + "</p>",
        )
    if not diffs:
        body += "<p>未登记对照，仅展示单轮结果。</p>"
    for pair in diffs:
        a = pair["base_run"]
        label = "登记对照" if pair["registered"] else "固定基线对比 · 非登记对照"
        body += (
            f'<h2 id="vs-{a}">{label}　{run_link(a)} → {rid}　'
            + link(f"diffs/{a}/{rid}/diff.json", "diff.json")
            + "</h2>"
        )
        body += '<p class="warn">' + labels(pair["warnings"]) + "</p>"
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
            "<section><b>实际 .config 差异</b><pre>"
            + ("配置证据缺失，不能比较" if cfg is None else escape("\n".join(cfg)) or "无变化")
            + "</pre></section>"
        )
        if targeted:
            body += excluded
        elif pair["changes"]:
            body += table(
                ["入口或子项", a, rid, "观察到的变化"], map(change_cells, pair["changes"])
            )
        else:
            body += "<p>未观察到变化</p>"
    observed = [
        [case_link(cid), status(row)]
        for cid, row in result["cases"].items()
        if not targeted or (row["status"] != "OUT_OF_SCOPE" and (not diffs or row["path"]))
    ]
    if observed:
        title = (
            "本轮全部判决与固定入口"
            if not targeted
            else ("本轮观测到的子项" if diffs else "本轮调度入口与观测到的子项")
        )
        body += f"<h2>{title}</h2>" + table(["入口或子项", "状态 · 原始证据"], observed)
    page(site, f"run-{rid}.html", rid + " · " + change["title"], body)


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
    latest = o["latest_comparable"]
    groups = defaultdict(list)
    children = defaultdict(list)
    for cid, meta in sorted(catalog.items()):
        groups[meta["collection"]].append(cid)
        if meta["path"]:
            children[meta["entry"]].append(cid)
    for cid, meta in catalog.items():
        name = meta["collection"]
        body = link(collection(name), name) + " / " + case_link(identity(meta["entry"]))
        if not meta["path"] and children[meta["entry"]]:
            body += "<p>子项：" + " ".join(case_link(c) for c in children[meta["entry"]]) + "</p>"
        rows = []
        for rid, r in runs.items():
            refs = []
            for row in changes[rid, cid]:
                base = row["base_run"]
                text = labels([row["kind"]]) if row["comparable"] else "不可比较"
                label = "固定基线 · " if r["base"] != base else ""
                refs.append(
                    link(f"run-{rid}.html#{row['ref']}", f"{label}{base} → {rid} · {text}")
                    + "　"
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
        body += table(["轮次", "修改", "状态与原因", "登记对照", "变化记录"], rows)
        page(site, f"case-{key(cid)}.html", cid, body)
    index = []
    for name, ids in groups.items():
        rows = []
        for cid in ids:
            m = catalog[cid]
            item = lookup(outputs[latest], m, cid)
            row = [
                case_link(cid),
                " / ".join(escape(n) for n in m["path"]) or "入口",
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
            name + " · 历史测试清单",
            "<p>涉及本集合的尝试："
            + " ".join(history)
            + "</p>"
            + table(["测试历史", "路径", latest], rows),
        )
    page(
        site,
        "tests.html",
        "Test 索引 · 所有历史路径",
        table(["集合", "测试历史", "路径", latest], index),
    )
