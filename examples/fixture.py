"""Synthetic TAP only. Exercise the real recipe CLI in a fresh ledger."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = """TAP version 13
1..3
# selftests: riscv: vector
# 1..1
#   KTAP version 1
#   1..1
#   ok 1 - initial # SKIP unavailable
# ok 1 - registers
not ok 1 selftests: riscv: vector # exit 1
ok 2 selftests: mm: alloc
ok 3 selftests: mm: map # SKIP unsupported
# KSELFTEST-DONE
"""
FULL = BASE.replace(" # SKIP unavailable", "").replace("not ok", "ok").replace(" # exit 1", "")
TRIAL = FULL.replace("1..3", "1..1").split("ok 2 selftests:")[0] + "# KSELFTEST-DONE\n"
LEGACY_NOTICE = (
    "KernelCI 安装清单全量，不含上游未注册测试。"
    "原版 runner -o 25；多台隔离 QEMU 按计划顺序拼接原始串口。"
)


def fixture(root):
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "list").write_text("riscv:vector\nmm:alloc\nmm:map\n")
        for key in ["kernel", "ramdisk", "tests"]:
            (d / key).write_text("fixture " + key)
        for rid, scope, parent, base, tap in [
            ("A", "full", None, None, BASE),
            ("B", "riscv", "A", "A", TRIAL),
            ("C", "full", "B", "A", FULL),
            ("D", "riscv:vector", "C", None, ""),
        ]:
            (d / "request").write_text("CONFIG_V=" + ("n" if rid == "A" else "y") + "\n")
            path = d / (rid + ".json")
            path.write_text(
                json.dumps(
                    {
                        "id": rid,
                        "version": "fixture-1",
                        "platform": "rv64 · synthetic",
                        "profile": "default",
                        "scope": scope,
                        **({"notice": LEGACY_NOTICE} if rid == "C" else {}),
                        "parent_run_id": parent,
                        "compare_to": base,
                        "env": {
                            "kernel": "test",
                            "tests": "test",
                            "ramdisk": "mock",
                            "toolchain": "mock",
                            "ramdisk_method": "fixture",
                        },
                        "paths": {
                            "kernel": "kernel",
                            "tests": "tests",
                            "ramdisk": "ramdisk",
                            "inventory": "list",
                            "config": rid + ".config",
                            "fragment": "request",
                            "build_log": rid + ".log",
                        },
                        "change": {
                            "kind": "baseline"
                            if rid == "A"
                            else "retest"
                            if rid == "C"
                            else "build",
                            "title": {
                                "A": "Stock",
                                "B": "Enable V",
                                "C": "Full replay",
                                "D": "Build attempt",
                            }[rid],
                            "what": (d / "request").read_text().strip(),
                            "why": "Exercise synthetic history",
                            "targets": ["riscv:vector"],
                            "explanation": {"riscv:vector": "Fixture only"},
                        },
                    }
                )
            )
            p = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "ksledger",
                    "--root",
                    str(root),
                    "recipe",
                    str(path),
                    "--",
                    sys.executable,
                    "-B",
                    str(Path(__file__).resolve()),
                    "--adapter",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            if p.returncode != (0 if tap else 2):
                raise RuntimeError(p.stdout + p.stderr)


def adapter(args):
    path = Path(os.environ["KSLEDGER_RECIPE"])
    rid = path.stem
    if args != {"A": [], "B": ["-c", "riscv"], "C": [], "D": ["-t", "riscv:vector"]}[rid]:
        sys.exit(1)
    if rid == "D":
        path.with_suffix(".log").write_text("synthetic compile error\n")
        sys.exit(10)
    path.with_suffix(".config").write_bytes((path.parent / "request").read_bytes())
    sys.stdout.write({"A": BASE, "B": TRIAL, "C": FULL}[rid])


if __name__ == "__main__":
    if sys.argv[1] == "--adapter":
        adapter(sys.argv[2:])
    else:
        fixture(Path(sys.argv[1]))
