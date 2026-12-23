"""CLI for collectors and reviewers. One JSON document per command."""

import argparse
import json
import sys
from pathlib import Path

from . import report, store
from .compare import audit, collection_history, compare, counts


def parser():
    cli = argparse.ArgumentParser(prog="python3 -m ksledger")
    cli.add_argument("--root", type=Path, default=Path("ledger"))
    sub = cli.add_subparsers(required=True, dest="op")
    for op in ["ingest", "capture"]:
        p = sub.add_parser(
            op,
            description="Capture requires a trusted command after --." if op == "capture" else None,
        )
        p.add_argument("spec", type=Path)
        p.add_argument("--config", required=True, type=Path)
        p.add_argument("--changes", type=Path, help="exact patch, build recipe or environment diff")
        p.add_argument("--inventory", type=Path, help="installed kselftest-list.txt")
        p.add_argument(
            "--select",
            action="append",
            help="exact collection or collection:entry; repeatable",
        )
        p.add_argument(
            "--asset",
            action="append",
            default=[],
            metavar="NAME=PATH",
            help="hash a local input",
        )
        if op == "ingest":
            p.add_argument("--serial", required=True, type=Path)
        else:
            p.add_argument("--timeout", type=int, default=3600)
    p = sub.add_parser("recipe", help="archive a trusted runner invocation after --")
    p.add_argument("spec", type=Path)
    p.add_argument("--timeout", type=int, default=3600)
    p = sub.add_parser("annotate")
    p.add_argument("note", type=Path)
    p = sub.add_parser("verify")
    p.add_argument("--baseline", help="verify the attempt history and its fixed-baseline audit instead of the original site")
    p.add_argument(
        "--site",
        type=Path,
        help="verify an exported directory instead of the current snapshot",
    )
    p.add_argument("--head", help="compare against a separately trusted receipt")
    sub.add_parser("build")
    p = sub.add_parser("report", help="rebuild the attempt history and fixed-baseline audit from sealed runs")
    p.add_argument("--baseline", required=True, help="complete full run for the secondary audit")
    p = sub.add_parser("diff")
    p.add_argument("before")
    p.add_argument("after")
    p = sub.add_parser("env")
    p.add_argument("query", help="run ID or version prefix")
    p.add_argument(
        "--manifest-only",
        action="store_true",
        help="check only manifest hashes; skip serial replay",
    )
    p = sub.add_parser("audit")
    p.add_argument("run")
    p = sub.add_parser(
        "collection",
        help="history of a single collection and its registered comparisons",
    )
    p.add_argument("name")
    p = sub.add_parser("history")
    p.add_argument("entry")
    p.add_argument("--sub", help="full subtest name")
    p.add_argument("--profile")
    sub.add_parser("list")
    return cli


def brief(r) -> dict:
    return {
        "id": r["id"],
        "at": r["at"],
        "version": r["version"],
        "scope": r["scope"],
        "profile": r["profile"],
        "complete": r["complete"],
        "issues": r["issues"],
        "caveats": r["caveats"],
        "entries": counts(r["entries"].values()),
        "subs": counts(s for e in r["entries"].values() for s in e["subs"]),
    }


def prepare(args):
    spec = store.read(args.spec)
    if args.inventory:
        ids = [
            i.strip()
            for i in args.inventory.read_text().splitlines()
            if i.strip() and not i.startswith("#")
        ]
        store.check("installed" not in spec or spec["installed"] == ids, "conflicting inventory")
        spec["installed"] = ids
        spec["inventory_sha256"] = store.digest(args.inventory)
    if args.select:
        selected = []
        for item in args.select:
            matches = [i for i in spec["installed"] if item in (i, i.split(":")[0])]
            store.check(matches, f"no registered entry for {item}")
            selected.extend(matches)
        wanted = set(selected)
        plan = [i for i in spec["installed"] if i in wanted]
        store.check("planned" not in spec or spec["planned"] == plan, "conflicting plan")
        spec["planned"] = plan
    if spec["scope"] == "full":
        spec.setdefault("planned", spec["installed"])
    for asset in args.asset:
        name, path = asset.split("=", 1)
        sha = store.digest(Path(path))
        if name in spec["env"]:
            store.check(spec["env"][name] == sha, f"asset mismatch: {name}")
        spec["env"][name] = sha
    return spec


def history(runs, args):
    store.check(any(args.entry in r["installed"] for r in runs), "unknown entry")
    for r in runs:
        if args.profile and args.profile != r["profile"]:
            continue
        entry = r["entries"].get(args.entry)
        state = "NOT_SCHEDULED" if args.entry in r["installed"] else "NOT_INSTALLED"
        point = entry or {}
        if entry and args.sub is not None:
            matches = [s for s in entry["subs"] if s["name"] == args.sub]
            state = "AMBIGUOUS" if matches else "UNOBSERVED"
            point = matches[0] if len(matches) == 1 else {}
        yield {
            "id": r["id"],
            "profile": r["profile"],
            "version": r["version"],
            "complete": r["complete"],
            "status": point.get("status", state),
            "line": point.get("line"),
            "reason": point.get("reason"),
            "change": r["change"]["what"],
            "explanation": r["change"]["explanation"].get(args.entry),
            "reviews": [
                n
                for n in r["reviews"]
                if n["entry"] == args.entry and (not args.sub or n.get("sub") == args.sub)
            ],
            "sub_counts": counts(entry["subs"]) if entry else None,
        }


def main(argv):
    tail = []
    if "--" in argv:
        pivot = argv.index("--")
        tail, argv = argv[pivot + 1 :], argv[:pivot]
    args = parser().parse_args(argv)
    root, op = args.root.resolve(), args.op
    if op == "recipe":
        from . import recipe

        run = recipe.run(root, args.spec, tail, args.timeout)
        rc = 0 if run["complete"] else 2
        return dict(brief(run), execution_status=run["execution_status"]), rc
    store.check(bool(tail) == (op == "capture"), "only capture requires a command after --")
    if op == "annotate":
        note = store.annotate(root, store.read(args.note))
        report.publish(root)
        return note, 0
    if op == "verify":
        result = report.verify(root, args.site, baseline=args.baseline)
        store.check(args.head is None or args.head == result["head"], "receipt mismatch")
        return result, 0
    if op == "report":
        site = report.publish(root, baseline=args.baseline)
        return {"site": str(site), "baseline": args.baseline}, 0
    if op == "build":
        return {"site": str(report.publish(root))}, 0
    spec = None
    if op in ("capture", "ingest"):
        spec = prepare(args)
        source = {"command": tail, "timeout": args.timeout} if tail else {"serial": args.serial}
        store.record(root, spec, args.config, changes=args.changes, **source)
        report.publish(root)
    with store.lock(root, exclusive=False):
        if op == "env" and args.manifest_only:
            return store.manifests(root, args.query), 0
        data = store.load(root)
        runs = data["runs"]
        by_id = {r["id"]: r for r in runs}
        if spec is not None:
            r = by_id[spec["id"]]
            result = brief(r)
            result.update(head=data["head"], current=data["current"], site=str(root / "site"))
            if r["base"]:
                diff = compare(by_id[r["base"]], r)
                result["delta"] = {
                    k: diff[k]
                    for k in (
                        "entries",
                        "subs",
                        "paired",
                        "paired_subs",
                        "warnings",
                        "flag_changes",
                    )
                }
            return result, 0 if r["complete"] else 2
        if op == "audit":
            r = by_id[args.run]
            store.check(r["base"], "audit requires a registered baseline")
            return audit(by_id[r["base"]], r), 0
        if op == "diff":
            a, b = by_id[args.before], by_id[args.after]
            d = compare(a, b)
            d["config_diff"] = store.config_diff(
                *(store.symbols(root / "runs" / r["id"] / "config.txt") for r in (a, b))
            )
            return d, 0
        if op == "list":
            return [brief(r) for r in runs], 0
        if op == "collection":
            track = collection_history(runs).get(args.name, [])
            store.check(track, "no runs scheduled this collection")
            for point in track:
                run = by_id[point["id"]]
                point.update(
                    {
                        k: run[k]
                        for k in (
                            "version",
                            "platform",
                            "at",
                            "profile",
                            "scope",
                            "change",
                            "issues",
                            "config_diff",
                        )
                    }
                )
                point["reviews"] = [
                    n for n in run["reviews"] if n["entry"].partition(":")[0] == args.name
                ]
            return track, 0
        if op == "history":
            return list(history(runs, args)), 0
        found = (
            [by_id[args.query]]
            if args.query in by_id
            else [r for r in runs if r["version"].startswith(args.query)]
        )
        store.check(found, "no matching version or run")
        return [{k: v for k, v in r.items() if k != "entries"} for r in found], 0


if __name__ == "__main__":
    try:
        result, rc = main(sys.argv[1:])
    except (ValueError, TypeError, AttributeError, OSError, KeyError, EOFError) as exc:
        result, rc = {"error": str(exc)}, 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(rc)
