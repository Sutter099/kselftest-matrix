"""Sealed, append-only runs. Derive verdicts exclusively from the serial stream."""

import fcntl
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .serial import parse

FILES = ("manifest.json", "config.txt", "serial.txt.gz", "changes.txt")
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def unique(items):
    out = {}
    for key, value in items:
        if key in out:
            raise ValueError(f"duplicate key: {key}")
        out[key] = value
    return out


def read(path):
    return json.loads(path.read_text(encoding="utf8"), object_pairs_hook=unique)


def save(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf8",
    )


@contextmanager
def lock(root, exclusive=True):
    root.mkdir(exist_ok=True, parents=True)
    with (root / ".lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield


def check(ok, message):
    if not ok:
        raise ValueError(message)


def validate(m):
    check(ID.fullmatch(m["id"]), "invalid run ID")
    check(
        not set(m).intersection(
            {
                "entries",
                "complete",
                "issues",
                "collections",
                "config_diff",
                "unexplained_config",
                "caveats",
                "symbols",
                "reviews",
                "line_count",
                "actual_serial_sha256",
                "actual_config_sha256",
            }
        ),
        "derived fields forbidden in input",
    )
    for key, reason in m.get("config_reasons", {}).items():
        check(
            re.fullmatch(r"CONFIG_\w+", key) and isinstance(reason, str) and reason.strip(),
            "bad Kconfig reason",
        )
    for key, value in m.get("requires", {}).items():
        check(
            re.fullmatch(r"CONFIG_\w+", key) and isinstance(value, str),
            "bad Kconfig requirement",
        )
        check(
            m.get("config_reasons", {}).get(key, "").strip(),
            f"missing config_reasons for {key}",
        )
    if m["change"]["kind"] == "config":
        check(m.get("requires"), "config experiment needs explicit requirements")
    check(m["scope"] in ("full", "targeted"), "unknown scope")
    for key in ["platform", "profile", "version"]:
        check(isinstance(m[key], str) and m[key].strip(), f"missing {key}")
    for key in ["planned", "installed"]:
        ids = m[key]
        check(
            isinstance(ids, list) and ids and len(set(ids)) == len(ids),
            f"invalid {key}",
        )
        check(
            all(re.fullmatch(r"[^:\s]+:[^:\s]+", i) for i in ids),
            f"invalid ID in {key}",
        )
    check(set(m["planned"]) <= set(m["installed"]), "entry not in inventory")
    if m["scope"] == "full":
        check(
            set(m["planned"]) == set(m["installed"]),
            "full plan differs from installed inventory",
        )
    for k in ["kernel", "tests", "ramdisk", "toolchain", "command"]:
        check(m["env"].get(k), f"missing env.{k}")
    c = m["change"]
    for k in ["kind", "title", "what", "why"]:
        check(isinstance(c.get(k), str) and c[k].strip(), f"change.{k} is required")
    c.setdefault("targets", [])
    c.setdefault("explanation", {})
    check(
        isinstance(c["targets"], list) and isinstance(c["explanation"], dict),
        "invalid change notes",
    )
    check(set(c["targets"]) <= set(m["planned"]), "target not planned")
    check(set(c["explanation"]) <= set(m["planned"]), "unknown entry in explanations")
    check(
        all(isinstance(s, str) and s.strip() for s in c["explanation"].values()),
        "empty explanation",
    )
    check(set(c["targets"]) <= set(c["explanation"]), "missing per-target explanation")
    check(
        c["kind"] == "baseline" or "extras" in m or (m.get("base") and c["targets"]),
        "change needs base and targets",
    )
    m.setdefault("base", None)
    m.setdefault("at", datetime.now(UTC).isoformat())
    check(datetime.fromisoformat(m["at"]).tzinfo, "timestamp must include timezone")
    m.setdefault("done", "# KSELFTEST-DONE")
    check(isinstance(m["done"], str) and m["done"].strip(), "completion marker required")


def symbols(config):
    values = []
    for line in config.read_text().splitlines():
        if match := re.fullmatch(r"(CONFIG_\w+)=(.*)", line):
            values.append(match.groups())
        elif match := re.fullmatch(r"# (CONFIG_\w+) is not set", line):
            values.append((match[1], "n"))
    # A zero-byte config is the sentinel for an unavailable recipe output.
    check(values or not config.stat().st_size, "no kernel symbols in config")
    return unique(values)


def unmet(m, config):
    return [
        f"{key}: expected {expected}, found {config.get(key, 'ABSENT')}"
        for key, expected in m.get("requires", {}).items()
        if config.get(key) != expected
    ]


def inspect(folder, m, *, detailed=False) -> dict:
    done, hashes, inventory, problems = [], [], [], []
    reading = False
    inventory_seen = False
    late_bindings = False
    line_count = 0
    raw_hash = hashlib.sha256()

    def lines():
        nonlocal reading, inventory_seen, late_bindings, line_count
        with gzip.GzipFile(str(folder / "serial.txt.gz"), "rb") as f:
            for n, raw in enumerate(f, 1):
                text = raw.decode("utf8", "replace").replace("\r", "")
                line_count = n
                raw_hash.update(raw)
                clean = text.rstrip("\n")
                if clean == m["done"]:
                    done.append(n)
                elif done:
                    if clean.startswith("IKCONFIG_SHA256 ") or clean in (
                        "INSTALLED_BEGIN",
                        "INSTALLED_END",
                    ):
                        late_bindings = True
                elif clean.startswith("IKCONFIG_SHA256 "):
                    hashes.append(clean.split(" ")[1])
                elif clean == "INSTALLED_BEGIN":
                    if inventory_seen:
                        problems.append("repeated guest inventory")
                    inventory_seen = True
                    reading = True
                elif clean == "INSTALLED_END":
                    if not reading:
                        problems.append("unexpected end of guest inventory")
                    reading = False
                elif reading:
                    inventory.append(clean)
                yield text

    result = parse(lines(), m["planned"], done=m["done"], detailed=detailed)
    last = max(row["line"] or 0 for row in result["entries"].values())
    if len(done) != 1 or done[0] <= last:
        result["issues"].append("missing, early or repeated completion marker")
    config = symbols(folder / "config.txt")
    config_sha = digest(folder / "config.txt") if config else None
    if "extras" in m:
        check(bool(config) == m["config_available"], "inconsistent config availability")
        if not config:
            problems.append("config unavailable")
        problems.extend(f"{key} unavailable" for key, sha in m["observed"].items() if not sha)
        for name, actual in m["observed"].items():
            requested = m["env"][name]
            if (
                actual
                and re.fullmatch("[a-fA-F0-9]{64}", requested)
                and requested.lower() != actual
            ):
                problems.append(f"{name} digest mismatch")
        if m["inventory_source"] == "expected":
            problems.append("installed inventory unavailable; using expected inventory")
        if m["inventory_source"] == "mismatch":
            problems.append("inventory differs from plan source")
        if m["execution_status"] not in ("completed", "incomplete"):
            problems.append(m["execution_status"])
    else:
        check(config, "no kernel symbols in config")
    if late_bindings:
        problems.append("guest bindings after completion marker")
    if hashes and hashes != [config_sha]:
        problems.append("guest IKCONFIG mismatch")
    if reading or inventory_seen and inventory != m["installed"]:
        problems.append("guest inventory mismatch")
    if m.get("bind_guest") and (not hashes or not inventory):
        problems.append("missing guest bindings")
    if m.get("serial_sha256") and m["serial_sha256"] != raw_hash.hexdigest():
        problems.append("serial digest mismatch")
    if m.get("config_sha256") and m["config_sha256"] != config_sha:
        problems.append("config digest mismatch")
    if m.get("transport_error"):
        problems.append(m["transport_error"])
    missing = unmet(m, config) if config else []
    if missing and m.get("preflight_blocked"):
        for e in result["entries"].values():
            e.update(status="CONFIG_UNMET", reason="; ".join(missing))
        result["issues"] = []
    result["issues"].extend(missing + problems)
    warnings = []
    if not hashes:
        warnings.append("Guest config digest not captured; the effective configuration cannot be independently checked.")
    if any("malformed_inner_plan" in e["flags"] for e in result["entries"].values()):
        warnings.append("Malformed nested plan; child counts include only visible verdicts.")
    if m.get("notice"):
        warnings.append(m["notice"])
    return dict(
        m,
        **result,
        collections=list(
            dict.fromkeys(
                [i.split(":")[0] for i in m["installed"]] + m.get("empty_collections", [])
            )
        ),
        complete=not result["issues"],
        caveats=warnings,
        config_diff=[],
        actual_config_sha256=config_sha,
        actual_serial_sha256=raw_hash.hexdigest(),
        line_count=line_count,
        reviews=[],
    )


def config_diff(a, b):
    if not a or not b:
        return []
    return [
        f"{k}: {a.get(k, 'ABSENT')} → {b.get(k, 'ABSENT')}"
        for k in sorted(a.keys() | b.keys())
        if a.get(k) != b.get(k)
    ]


def manifests(root, query):
    """Cheap lookup: check manifest seals, not the full evidence chain."""
    parent = root / "runs"
    exact = ID.fullmatch(query) and (parent / query).is_dir()
    result = []
    for folder in [parent / query] if exact else parent.glob("*"):
        if folder.name.startswith("."):
            continue
        check(folder.is_dir() and not folder.is_symlink(), "unexpected archive path")
        receipt = read(folder / "seal.json")
        path = folder / "manifest.json"
        check(
            not path.is_symlink() and digest(path) == receipt["files"]["manifest.json"],
            "manifest digest mismatch",
        )
        m = read(path)
        check(m["id"] == folder.name, "manifest identity mismatch")
        if exact or m["version"].startswith(query):
            result.append((receipt["sequence"], m))
    check(result, "no matching version or run")
    return [item for _, item in sorted(result, key=lambda pair: pair[0])]


def check_links(m, rows):
    check(m["base"] is None or any(r["id"] == m["base"] for r in rows), "unknown baseline")
    if "extras" in m:
        check(m["base"] == m["compare_to"], "conflicting comparison")
        parent = m["parent_run_id"]
        check(
            parent is None or any(r["id"] == parent for r in rows),
            "unknown parent_run_id",
        )


def load(root, *, detailed=False) -> dict:
    """Read a consistent snapshot while holding the caller's lock."""
    rows = []
    previous = None
    folders = []
    for d in (root / "runs").glob("*"):
        if d.name.startswith("."):
            continue
        check(
            not d.is_symlink() and d.is_dir() and ID.fullmatch(d.name),
            f"unexpected archive path: {d}",
        )
        receipt = read(d / "seal.json")
        manifest = d / "manifest.json"
        check(
            not manifest.is_symlink() and manifest.is_file(),
            f"{d.name}: missing manifest.json",
        )
        m = read(manifest)
        files = evidence_files(m)
        check(set(receipt["files"]) == set(files), f"{d.name}: inconsistent sealed files")
        for file in files:
            path = d / file
            check(
                not path.is_symlink() and path.is_file() and digest(path) == receipt["files"][file],
                f"{d.name}: missing or modified {file}",
            )
        folders.append((receipt["sequence"], d, receipt, m))
    for index, (number, d, receipt, m) in enumerate(sorted(folders), 1):
        check(
            index == number and previous == receipt["previous"],
            f"{d.name}: broken receipt chain",
        )
        previous = digest(d / "seal.json")
        validate(m)
        check_links(m, rows)
        check(m["id"] == d.name, "manifest identity mismatch")
        run = inspect(d, m, detailed=detailed)
        if m["base"]:
            run["config_diff"] = config_diff(
                symbols(d.parent / m["base"] / "config.txt"), symbols(d / "config.txt")
            )
        run["unexplained_config"] = [
            v.split(":", 1)[0]
            for v in run["config_diff"]
            if not m.get("config_reasons", {}).get(v.split(":", 1)[0], "").strip()
        ]
        if run["unexplained_config"]:
            run["caveats"].append(
                "Unexplained config differences: "
                + ", ".join(run["unexplained_config"][:8])
                + f" ({len(run['unexplained_config'])} total)."
            )
        rows.append(run)
    current = next(
        (
            r["id"]
            for r in reversed(rows)
            if r["scope"] == "full" and r["complete"] and r["profile"] == "default"
        ),
        None,
    )
    by_id = {r["id"]: r for r in rows}
    sources = {d.name: (d, m) for _, d, _, m in folders}
    review_runs = {} if detailed else by_id
    chain = hashlib.sha256((previous or "").encode())
    for path in sorted((root / "reviews").glob("*.json")):
        check(not path.is_symlink(), "invalid review path")
        obj = read(path)
        note = obj["review"]
        check(
            path.stem == note["id"] and review_digest(note) == obj["sha256"],
            f"review seal mismatch: {path}",
        )
        # Reviews cite legacy display names, not detailed audit identities.
        rid = note["run"]
        if detailed and rid not in review_runs:
            review_runs[rid] = inspect(*sources[rid])
        validate_note(review_runs, note)
        check(
            note["serial_sha256"]
            == review_runs[rid]["actual_serial_sha256"]
            == by_id[rid]["actual_serial_sha256"],
            "review log changed",
        )
        by_id[rid]["reviews"].append(note)
        chain.update(obj["sha256"].encode())
    return {
        "current": current,
        "runs": rows,
        "head": chain.hexdigest(),
        "run_head": previous,
    }


def review_digest(note):
    return hashlib.sha256(json.dumps(note, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def validate_note(runs, note):
    check(ID.fullmatch(note["id"]), "invalid review ID")
    check(
        set(note)
        <= {
            "id",
            "at",
            "run",
            "author",
            "entry",
            "sub",
            "lines",
            "reason",
            "confidence",
            "serial_sha256",
        },
        "unexpected review fields",
    )
    check(
        note["confidence"] in ["hypothesis", "observed", "controlled", "refuted", "unknown"],
        "bad confidence",
    )
    check(
        note["reason"].strip() and note["author"].strip(),
        "review needs reason and author",
    )
    r = runs[note["run"]]
    e = r["entries"][note["entry"]]
    refs = note["lines"]
    check(
        isinstance(refs, list)
        and refs
        and all(type(n) is int and 1 <= n <= r["line_count"] for n in refs),
        "bad line numbers",
    )
    if note.get("sub"):
        matches = [s for s in e["subs"] if s["name"] == note["sub"]]
        check(
            len(matches) == 1 and matches[0]["line"] in refs,
            "cite the unique subtest verdict",
        )
    elif e["line"]:
        check(e["line"] in refs, "cite the entry verdict")


def annotate(root, spec):
    with lock(root):
        by_id = {r["id"]: r for r in load(root)["runs"]}
        note = dict(spec, at=datetime.now(UTC).isoformat())
        validate_note(by_id, note)
        note["serial_sha256"] = by_id[note["run"]]["actual_serial_sha256"]
        dest = root / "reviews"
        dest.mkdir(exist_ok=True)
        path = dest / (note["id"] + ".json")
        check(not path.exists(), "review already exists")
        with tempfile.TemporaryDirectory(dir=dest) as temp:
            stage = Path(temp) / "note"
            save(stage, {"review": note, "sha256": review_digest(note)})
            os.rename(stage, path)
        return note


@contextmanager
def staging(root, m):
    """Serialize preflight, execution and atomic publication under the same lock."""
    with lock(root):
        data = load(root)
        parent = root / "runs"
        parent.mkdir(exist_ok=True)
        dest = parent / m["id"]
        check(not os.path.lexists(dest), f"{dest.name} already recorded")
        check_links(m, data["runs"])
        with tempfile.TemporaryDirectory(dir=parent, prefix=".record-") as tmp:
            stage = Path(tmp) / "run"
            stage.mkdir()
            yield stage
            receipt = {
                "sequence": len(data["runs"]) + 1,
                "previous": data["run_head"],
                "files": {k: digest(stage / k) for k in evidence_files(m)},
            }
            save(stage / "seal.json", receipt)
            os.rename(stage, dest)


def evidence_files(m):
    extras = m.get("extras", [])
    check(
        isinstance(extras, list)
        and all(isinstance(name, str) for name in extras)
        and len(set(extras)) == len(extras)
        and set(extras)
        <= {
            "recipe.json",
            "candidate.patch",
            "fragment.txt",
            "build.log",
            "runner.stderr.txt",
            "runner.stdout.txt",
            "kselftest-list.txt",
            "expected-list.txt",
            "invalid-config.txt",
        },
        "invalid extras",
    )
    return (*FILES, *extras)


def finish(stage, m, serial, changes=None):
    with (
        serial.open("rb") as src,
        gzip.GzipFile(str(stage / "serial.txt.gz"), "wb", mtime=0) as out,
    ):
        shutil.copyfileobj(src, out)
    if changes:
        shutil.copyfile(changes, stage / "changes.txt")
    else:
        save(stage / "changes.txt", m["change"])
    result = inspect(stage, m)
    if "extras" in m and m["execution_status"] == "completed" and not result["complete"]:
        result["execution_status"] = m["execution_status"] = "incomplete"
    if "extras" in m:
        m["actual"] = result["actual"] = {
            "started_entries": [k for k, e in result["entries"].items() if e["start"]],
            "verdict_entries": [k for k, e in result["entries"].items() if e["line"]],
            "serial_sha256": result["actual_serial_sha256"],
            "config_sha256": result["actual_config_sha256"],
        }
    save(stage / "manifest.json", m)
    return result


def record(root, spec, config, *, serial=None, changes=None, command=None, timeout=3600) -> dict:
    check(bool(command) != bool(serial), "provide serial or capture argv")
    check(timeout > 0, "nonpositive timeout")
    m = json.loads(json.dumps(spec))
    if command:
        m["env"]["command"] = command
        m["at"] = datetime.now(UTC).isoformat()
    validate(m)
    check("preflight_blocked" not in m, "reserved preflight field")
    if m["change"]["kind"] in {"kernel", "selftest", "userspace", "build", "runner"}:
        check(
            changes and changes.stat().st_size,
            "supply the exact patch or change record via --changes",
        )
    check("extras" not in m, "reserved extras field")
    with staging(root, m) as stage:
        shutil.copyfile(config, stage / "config.txt")
        values = symbols(stage / "config.txt")
        check(values, "no kernel symbols in config")
        missing = unmet(m, values)
        if command:
            m["env"].update(command=command, cwd=str(Path.cwd()), timeout=timeout)
            serial = stage.parent / "serial"
            with serial.open("wb") as out:
                if missing:
                    m["preflight_blocked"] = True
                else:
                    try:
                        proc = subprocess.run(
                            command,
                            stdout=out,
                            stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL,
                            timeout=timeout,
                            check=False,
                        )
                        m["returncode"] = proc.returncode
                        if proc.returncode:
                            m["transport_error"] = f"capture exit {proc.returncode}"
                    except (OSError, subprocess.TimeoutExpired) as err:
                        m["transport_error"] = str(err)
            m["finished"] = datetime.now(UTC).isoformat()
        assert serial is not None
        return finish(stage, m, serial, changes)
