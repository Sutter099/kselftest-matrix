"""CLI for collectors and reviewers. One JSON document per command."""

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import report, store
from .compare import audit, collection_history, compare, counts


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def parser():
    cli = argparse.ArgumentParser(prog="python3 -m ksledger")
    cli.add_argument("--root", type=Path, default=Path("ledger"))
    sub = cli.add_subparsers(required=True, dest="op")
    p = sub.add_parser("qemu", help="build local sources and capture an isolated RV64 QEMU experiment")
    p.add_argument("--kernel", required=True, type=Path, help="Linux source tree containing kselftests")
    p.add_argument("--qemu", required=True, type=Path, help="QEMU source tree or qemu-system-riscv64 executable")
    rootfs = p.add_mutually_exclusive_group(required=True)
    rootfs.add_argument("--busybox", type=Path, help="BusyBox source tree for a static guest rootfs")
    rootfs.add_argument("--ramdisk", type=Path, help="existing newc initramfs, optionally gzip-compressed")
    p.add_argument("--id", help="fresh run ID; default: a UTC timestamp")
    p.add_argument("--workdir", type=Path, help="prepared inputs and build cache; default: ROOT/inputs")
    p.add_argument("--kernel-build", type=Path, help="kernel output directory; default: reuse configured tree or a fresh output")
    p.add_argument("--busybox-build", type=Path, help="BusyBox output directory")
    p.add_argument("--qemu-build", type=Path, help="QEMU build directory")
    p.add_argument("--config", type=Path, help="initial kernel configuration; otherwise preserve existing config or use defconfig")
    p.add_argument("--fragment", action="append", type=Path, default=[], help="kernel config fragment; repeatable")
    p.add_argument("--cross-compile", default=os.environ.get("CROSS_COMPILE", "riscv64-linux-gnu-"))
    p.add_argument("--jobs", type=positive_int, default=min(os.cpu_count() or 1, 8))
    p.add_argument("--targets", nargs="+", default=[], help="selftest collections to build; default: all upstream targets")
    p.add_argument("--scope", default="full", help="full installed suite, one collection, or collection:entry")
    p.add_argument("--cpu", default="rv64,v=true,supm=true")
    p.add_argument("--smp", type=positive_int, default=4)
    p.add_argument("--memory", default="2G")
    p.add_argument("--firmware", type=Path, help="OpenSBI firmware override; otherwise resolve from QEMU")
    p.add_argument("--timeout", type=positive_int, default=3600, help="guest wall-clock limit in seconds")
    p.add_argument("--test-timeout", type=positive_int, default=45, help="official runner timeout per entry")
    p.add_argument("--compare-to", help="existing run to compare against")
    p.add_argument("--parent-run-id", help="existing run this attempt derives from")
    p.add_argument("--profile", default="rv64-qemu")
    p.add_argument("--title", default="Source-built RV64 experiment")
    p.add_argument("--why", default="Measure kselftests built from the supplied Linux source")
    p.add_argument("--prepare-only", action="store_true", help="build verified inputs and recipe without launching a guest")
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
    p.add_argument("--baseline", help="audit baseline override; default: earliest eligible complete full run")
    p.add_argument(
        "--site",
        type=Path,
        help="verify an exported directory instead of the current snapshot",
    )
    p.add_argument("--head", help="compare against a separately trusted receipt")
    p = sub.add_parser("report", help="rebuild the unified site from sealed runs, with optional fixed-baseline audit")
    p.add_argument("--baseline", help="audit baseline override; default: earliest eligible complete full run")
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
    if op == "qemu":
        from . import qemu_adapter, qemu_build, recipe

        store.check(not tail, "qemu takes build and scope options, not an external adapter command")
        args.id = args.id or datetime.now(UTC).strftime("Q%Y%m%dT%H%M%S%fZ")
        store.check(store.ID.fullmatch(args.id), "invalid run ID")
        store.check(not (root / "runs" / args.id).exists(), "run already recorded")
        for ref in (args.compare_to, args.parent_run_id):
            if ref:
                store.check(store.ID.fullmatch(ref), "invalid referenced run ID")
                store.check((root / "runs" / ref / "seal.json").is_file(), f"unknown referenced run: {ref}")
        prepared = qemu_build.prepare(root, args)
        if args.prepare_only:
            return {"id": args.id, "recipe": str(prepared), "prepared": True}, 0
        run = recipe.run(root, prepared, [sys.executable, "-B", qemu_adapter.__file__], args.timeout + 10)
        site = report.publish(root)
        return dict(brief(run), execution_status=run["execution_status"], recipe=str(prepared),
                    site=str(site)), 0 if run["complete"] else 2
    if op == "recipe":
        from . import recipe

        run = recipe.run(root, args.spec, tail, args.timeout)
        report.publish(root)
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
        return {"site": str(site)}, 0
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
