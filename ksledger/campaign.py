"""Replay sealed observations into an attempt overview and fixed-baseline audit."""

import shutil
from collections import Counter, defaultdict
from urllib.parse import quote

from . import report, store
from .compare import MISSING, category

VERSION = {"schema": "ksledger.audit/1", "parser": "serial.detail/7"}


def identity(entry, path=()):
    collection, program = entry.split(":")
    return collection + ":" + "/".join(quote(s, safe="") for s in [program, *path])


def observation(run, row) -> dict:
    end = row["line"] or row.get("start")
    evidence = None
    if end:
        evidence = {
            "file": f"evidence/{run['id']}/serial.txt",
            "start": row.get("start") or end,
            "end": end,
        }
    item = {"status": row["status"], "reason": row["reason"], "evidence": evidence}
    if "identity_source" in row:
        item["identity_source"] = row["identity_source"]
    if "parent_identity_source" in row:
        item["parent_identity_source"] = row["parent_identity_source"]
    if "identity_line" in row:
        item["identity_evidence"] = {
            "file": f"evidence/{run['id']}/serial.txt",
            "start": row["identity_line"],
            "end": row["identity_line"],
        }
    return item


def unavailable(status, reason) -> dict:
    return {"status": status, "reason": reason, "evidence": None}


def results(run, catalog):
    cases = {}
    warnings = []
    for entry in run["installed"]:
        cid = identity(entry)
        collection, program = entry.split(":")
        meta = {"entry": entry, "collection": collection, "program": program}
        catalog[cid] = dict(**meta, path=[])
        if entry not in run["entries"]:
            continue
        row = run["entries"][entry]
        point = observation(run, row)
        if row.get("ambiguous_top"):
            point = unavailable("AMBIGUOUS", "Duplicate entry verdicts")
            point["observations"] = [observation(run, v) for v in row["verdicts"]]
        elif row["status"] in MISSING:
            point.update(
                status="UNOBSERVED",
                reason=row["reason"] or ("Start seen, no verdict" if row["start"] else "No verdict"),
            )
        point.update(flags=row["flags"], warnings=row["warnings"])
        warnings.extend(f"{entry}: {w}" for w in row["warnings"])
        cases[cid] = point
        grouped = defaultdict(list)
        for key, level in [("parents", "parent"), ("subs", "leaf")]:
            for item in row[key]:
                path = item["path"]
                unresolved = item.get("unresolved_path")
                if unresolved or item.get("unnamed") or not path:
                    child = f"{cid}/!unknown/{run['id']}/{item['line']}"
                else:
                    child = identity(entry, path)
                catalog[child] = dict(**meta, path=path)
                if unresolved or item.get("unnamed") or not item["path"]:
                    catalog[child].update(
                        observed_run=run["id"],
                        identity_issue="missing_name" if item.get("unnamed") or not item["path"] else "incomplete_path",
                    )
                grouped[child].append((level, item))
        for child, group in grouped.items():
            level, v = group[0]
            if len(group) > 1 or v.get("ambiguous") or row.get("ambiguous_top"):
                item = unavailable("AMBIGUOUS", "Duplicate or missing name or incomplete path; not paired")
                item["observations"] = [dict(observation(run, s), level=k) for k, s in group]
                if "observed_run" in catalog[child]:
                    warnings.append(f"{catalog[child]['entry']} · line {v['line']}: Unresolved identity; raw verdict retained")
                else:
                    warnings.append(f"{child}: {item['reason']}")
            else:
                item = dict(observation(run, v), level=level)
            cases[child] = item
    return dict(
        **VERSION,
        run_id=run["id"],
        parent_run_id=run.get("parent_run_id") if "extras" in run else None,
        compare_to=run["base"],
        complete=run["complete"],
        execution_status=run["execution_status"]
        if "extras" in run
        else ("completed" if run["complete"] else "incomplete"),
        issues=[s.replace(": NOT_STARTED", ": UNOBSERVED") for s in run["issues"]],
        warnings=warnings,
        planned=run["planned"],
        serial_sha256=run["actual_serial_sha256"],
        cases=cases,
    )


def lookup(result, meta, cid):
    if cid in result["cases"]:
        return result["cases"][cid]
    if meta["entry"] not in result["planned"] and result["scope"] == "targeted":
        return unavailable("OUT_OF_SCOPE", "Not selected for this attempt")
    return unavailable("UNOBSERVED", "No matching verdict in this attempt")


def incompatible(a, b):
    problems = [key for key in ("platform", "profile") if a[key] != b[key]]
    if a["env"]["tests"] != b["env"]["tests"] or a.get("observed", {}).get(
        "tests", a["env"]["tests"]
    ) != b.get("observed", {}).get("tests", b["env"]["tests"]):
        problems.append("test_definition")
    return problems


def difference(a, b, results_by_run, catalog, configs) -> dict:
    base, head = a["id"], b["id"]
    left, right = results_by_run[base], results_by_run[head]
    warnings = incompatible(a, b)
    if not a["complete"] or not b["complete"]:
        warnings.append("incomplete")
    rows = []
    unpaired = {base: [], head: []}
    for cid in sorted(left["cases"].keys() | right["cases"].keys()):
        meta = catalog[cid]
        if "observed_run" in meta:
            unpaired[meta["observed_run"]].append(cid)
            continue
        x, y = [lookup(r, meta, cid) for r in (left, right)]
        old, new = x["status"], y["status"]
        if old == new == "OUT_OF_SCOPE":
            continue
        if "AMBIGUOUS" in (old, new):
            kind = "ambiguous"
        elif "OUT_OF_SCOPE" in (old, new):
            kind = "scope"
        elif "UNOBSERVED" in (old, new):
            kind = "unobserved"
        elif x.get("level") != y.get("level"):
            kind = "definition_changed"
        elif old != new:
            kind = category(old, new)
        elif x["reason"] != y["reason"]:
            kind = "reason_changed"
        elif x.get("flags") != y.get("flags"):
            kind = "flags_changed"
        else:
            continue
        rows.append(
            {
                "ref": report.key(base) + "-" + report.key(cid),
                "case_id": cid,
                "base_run": base,
                "head_run": head,
                "before": x,
                "after": y,
                "kind": kind,
                "comparable": not warnings
                and kind not in {"scope", "unobserved", "ambiguous", "definition_changed"},
            }
        )
    # A vanishing path and a new path are clues, never a proposed pairing.
    for side in ("before", "after"):
        if not any(
            r["kind"] == "unobserved"
            and r[side]["status"] == "UNOBSERVED"
            and r["before"]["status"] != r["after"]["status"]
            for r in rows
        ):
            break
    else:
        if a["complete"] and b["complete"]:
            warnings.append("possible_rename_unpaired")
    config = None
    if configs[base] and configs[head]:
        config = store.config_diff(configs[base], configs[head])
    return dict(
        **VERSION,
        base_run=base,
        head_run=head,
        registered=b["base"] == base,
        config_diff=config,
        warnings=warnings,
        changes=rows,
        unpaired=unpaired,
    )


def build(root, site, *, baseline=None):
    data = store.load(root, detailed=True)
    store.check(data["runs"], "no runs")
    runs = {
        r["id"]: r if "extras" in r else {
            k: v for k, v in r.items() if k not in {"parent_run_id", "requested_scope", "observed"}
        }
        for r in data["runs"]
    }
    points = report.attempts(runs.values())
    eligible = [
        rid for rid, point in points.items()
        if point["scope"] == "full" and point["complete"]
        and point["denominator"] and point["installed"] and not point["missing"]
    ]
    if baseline is not None:
        store.check(baseline in runs, "unknown baseline")
        store.check(baseline in eligible, "need complete full baseline with nonempty inventory and unambiguous entry verdicts")
    else:
        baseline = eligible[0] if eligible else None
    base = runs.get(baseline)
    fixed = [identity(k) for k in base["installed"]] if base else []
    latest_attempt = next(reversed(runs))
    latest_full = eligible[-1] if eligible else None
    collection_run = latest_full or latest_attempt
    catalog = {}
    outputs = {}
    configs = {}
    for rid, r in runs.items():
        source = root / "runs" / rid
        configs[rid] = store.symbols(source / "config.txt")
        dest = site / "evidence" / rid
        report.evidence(source, dest, r)
        for name in r.get("extras", []):
            shutil.copyfile(
                source / name,
                dest / (name + ".txt" if not name.endswith(".txt") else name),
            )
        outputs[rid] = dict(results(r, catalog), scope=r["scope"])
    pairs = {}
    for rid, r in runs.items():
        result = outputs[rid]
        # Materialize fixed entries even on failed, targeted and changed installations.
        for cid in fixed:
            result["cases"].setdefault(cid, lookup(result, catalog[cid], cid))
        for cid, item in result["cases"].items():
            item.update(catalog[cid])
        out = site / "runs" / rid
        out.mkdir(parents=True)
        store.save(out / "results.json", result)
        if r["base"]:
            pairs[r["base"], rid] = difference(runs[r["base"]], r, outputs, catalog, configs)
    audit = None
    if base:
        audit_points = {}
        audit_trend = []
        base_inventory = set(base["installed"])
        for rid, r in runs.items():
            result = outputs[rid]
            blocked = incompatible(base, r)
            if rid != baseline and not audit_trend:
                blocked.append("before_baseline")
            if r["scope"] != "full":
                blocked.append("targeted")
            if set(r["installed"]) != base_inventory:
                blocked.append("inventory_changed")
            if not r["complete"]:
                blocked.append("incomplete")
            counts = Counter(result["cases"][k]["status"] for k in fixed)
            missing = counts["UNOBSERVED"] + counts["AMBIGUOUS"]
            if missing or counts["OUT_OF_SCOPE"]:
                blocked.append("coverage_gap")
            if not blocked:
                audit_trend.append(rid)
            point = audit_points[rid] = {
                "counts": dict(counts),
                "missing": missing,
                "excluded": blocked,
                "local_gains": [],
                "pending": [],
                "confirmed_by": {},
            }
            if r["base"] and r["scope"] == "targeted":
                point["local_gains"] = [
                    x["case_id"]
                    for x in pairs[r["base"], rid]["changes"]
                    if x["comparable"] and x["kind"] in {"recovered", "coverage"}
                ]
        latest = audit_trend[-1]
        # Only a full descendant carrying the same observed PASS provides follow-up.
        for rid, point in audit_points.items():
            if not point["local_gains"]:
                continue
            pending = set(point["local_gains"])
            for full in audit_trend:
                ancestor = runs[full].get("parent_run_id")
                while ancestor and ancestor != rid:
                    ancestor = runs[ancestor].get("parent_run_id")
                if ancestor and not incompatible(runs[rid], runs[full]):
                    for c in sorted(pending):
                        seen = outputs[full]["cases"].get(c, {})
                        if seen.get("status") == "PASS" and seen.get("level") == outputs[rid]["cases"][
                            c
                        ].get("level"):
                            point["confirmed_by"][c] = full
                            pending.remove(c)
            point["pending"] = sorted(pending)
        if latest != baseline and (baseline, latest) not in pairs:
            pairs[baseline, latest] = difference(base, runs[latest], outputs, catalog, configs)
        summary = defaultdict(list)
        for cid in fixed:
            old, new = [outputs[k]["cases"][cid]["status"] for k in (baseline, latest)]
            summary[category(old, new)].append(cid)
        change = (audit_points[latest]["counts"].get("PASS", 0)
                  - audit_points[baseline]["counts"].get("PASS", 0))
        audit = dict(
            baseline=baseline,
            latest_comparable=latest,
            platform=base["platform"],
            profile=base["profile"],
            fixed=fixed,
            denominator=len(fixed),
            unit="installed_entry",
            runs=audit_points,
            trend=audit_trend,
            summary=dict(summary),
            delta_pp=round(100 * change / len(fixed), 2),
        )
    for (a, b), pair in pairs.items():
        folder = site / "diffs" / a / b
        folder.mkdir(parents=True)
        store.save(folder / "diff.json", pair)
    overview = dict(
        schema="ksledger.overview/3",
        parser=VERSION["parser"],
        archive_head=data["head"],
        latest_attempt=latest_attempt,
        latest_complete_full=latest_full,
        collection_run=collection_run,
        unit="planned_entry",
        runs=points,
        trend=list(runs),
        fixed_baseline=audit,
    )
    groups = defaultdict(list)
    for entry in runs[collection_run]["planned"]:
        cid = identity(entry)
        groups[catalog[cid]["collection"]].append(cid)
    overview["collections"] = {
        name: {
            "run_id": collection_run,
            "ids": ids,
            "counts": dict(Counter(outputs[collection_run]["cases"][cid]["status"] for cid in ids)),
        }
        for name, ids in sorted(groups.items())
    }
    store.save(site / "overview.json", overview)
    from .views import render

    render(site, {rid: report.display_metadata(r) for rid, r in runs.items()}, outputs, catalog, pairs)
    return dict(
        data, current=collection_run, attempts=points, baseline=baseline,
        latest_attempt=latest_attempt, latest_complete_full=latest_full, collection_run=collection_run,
    )
