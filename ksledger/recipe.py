"""Run a trusted foreground adapter, preserving intent separately from evidence."""

import json
import os
import shutil
import signal
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from . import store
from .store import check

ASSETS = ("kernel", "ramdisk", "tests")
FIELDS = {
    "id",
    "platform",
    "profile",
    "version",
    "scope",
    "change",
    "env",
    "paths",
    "compare_to",
    "parent_run_id",
    "requires",
    "config_reasons",
    "done",
    "bind_guest",
    "notice",
    "ramdisk_method",
}
REQUIRED = {*ASSETS, "config", "inventory"}
OPTIONAL = {"expected_inventory", "serial", "patch", "fragment", "build_log"}


def inventory(raw):
    return [
        s
        for line in raw.decode("utf8", "replace").splitlines()
        if (s := line.strip()) and not s.startswith("#")
    ]


def execute(m, out, err):
    env = m["env"]
    try:
        with subprocess.Popen(
            env["command"],
            stdout=out,
            stderr=err,
            stdin=subprocess.DEVNULL,
            env=dict(os.environ, KSLEDGER_RECIPE=env["recipe"]),
            start_new_session=True,
        ) as proc:
            try:
                rc = proc.wait(timeout=env["timeout"])
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                m["returncode"] = proc.wait()
                return "timeout"
            m["returncode"] = rc
            return {
                0: "completed",
                10: "build_failed",
                11: "boot_failed",
                124: "timeout",
            }.get(rc, "runner_failed")
    except OSError as exc:
        m["transport_error"] = str(exc)
        return "runner_failed"


def run(root: Path, path: Path, command: list[str], timeout: int) -> dict:
    check(command and timeout > 0, "need adapter command and positive timeout")
    path = path.resolve()
    raw = path.read_bytes()
    m = json.loads(raw, object_pairs_hook=store.unique)
    check(set(m) <= FIELDS, f"unknown recipe fields: {sorted(set(m) - FIELDS)}")
    check(isinstance(m.get("notice", ""), str), "notice must be a string")
    check(REQUIRED <= set(m["paths"]) <= REQUIRED | OPTIONAL, "invalid recipe paths")
    for k in ASSETS:
        check(isinstance(m["env"].get(k), str) and m["env"][k].strip(), f"missing env.{k}")
    check(
        all(isinstance(v, str) and v.strip() and "\0" not in v for v in m["paths"].values()),
        "invalid recipe path",
    )
    paths = {k: path.parent / v for k, v in m["paths"].items()}
    if "fragment" in paths:
        check(
            paths["fragment"].resolve() != paths["config"].resolve(),
            "fragment is not final config",
        )
    scope = m["scope"]
    argv = command if scope == "full" else [*command, "-t" if ":" in scope else "-c", scope]
    m["env"].update(command=argv, cwd=str(Path.cwd()), timeout=timeout, recipe=str(path))
    installed = paths["inventory"]
    original = installed.read_bytes() if installed.is_file() else b""
    fallback = "expected_inventory" in paths or not inventory(original)
    if fallback:
        check(
            "expected_inventory" in paths,
            "need installed or expected_inventory before launch",
        )
        original = paths["expected_inventory"].read_bytes()
    ids = inventory(original)
    plan = [i for i in ids if scope in ("full", i, i.partition(":")[0])]
    check(plan, "scope not in inventory")
    m.update(
        requested_scope=scope,
        scope="full" if scope == "full" else "targeted",
        installed=ids,
        planned=plan,
        extras=[],
    )
    m.setdefault("parent_run_id", None)
    m.setdefault("compare_to", None)
    m["base"] = m["compare_to"]
    m.setdefault("ramdisk_method", "prebuilt")
    m.setdefault(
        "change",
        {"kind": "attempt", "title": m["id"], "what": "Not recorded", "why": "Not recorded"},
    )
    store.validate(m)
    with store.staging(root, m) as stage:

        def extra(name):
            m["extras"].append(name)
            return stage / name

        extra("recipe.json").write_bytes(raw)
        for key, name in [("patch", "candidate.patch"), ("fragment", "fragment.txt")]:
            if key in paths:
                shutil.copyfile(paths[key], extra(name))
        stdout = stage.parent / "stdout"
        serial = paths.get("serial", stdout)
        check(not os.path.lexists(serial), "serial output already exists")
        with stdout.open("wb") as out, extra("runner.stderr.txt").open("wb") as err:
            m["at"] = datetime.now(UTC).isoformat()
            m["execution_status"] = execute(m, out, err)
        m["finished"] = datetime.now(UTC).isoformat()
        if "build_log" in paths and paths["build_log"].is_file():
            shutil.copyfile(paths["build_log"], extra("build.log"))
        config = stage / "config.txt"
        if paths["config"].is_file():
            shutil.copyfile(paths["config"], config)
            try:
                store.symbols(config)
            except ValueError:
                config.rename(extra("invalid-config.txt"))
        if not config.exists():
            config.touch()
        m["config_available"] = bool(config.stat().st_size)
        actual = b""
        if installed.is_file():
            actual = installed.read_bytes()
            extra("kselftest-list.txt").write_bytes(actual)
            m["inventory_sha256"] = store.digest(stage / "kselftest-list.txt")
        if fallback or actual != original:
            extra("expected-list.txt").write_bytes(original)
        observed_ids = inventory(actual)
        m["inventory_source"] = "installed" if observed_ids == ids else "mismatch"
        if not observed_ids:
            m["inventory_source"] = "expected"
        m["observed"] = {k: store.digest(paths[k]) if paths[k].is_file() else None for k in ASSETS}
        if serial != stdout:
            stdout.rename(extra("runner.stdout.txt"))
            if not serial.is_file():
                m["transport_error"] = m.get("transport_error", "serial file unavailable")
                serial = stage.parent / "empty"
                serial.touch()
        return store.finish(stage, m, serial)
