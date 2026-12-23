import gzip
import hashlib
import json
import os
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from ksledger import qemu_adapter


CONFIG = (b'CONFIG_INITRAMFS_SOURCE=""\nCONFIG_IKCONFIG=y\nCONFIG_IKCONFIG_PROC=y\n')
IMAGE = b"kernel IKCFG_ST" + gzip.compress(CONFIG, mtime=0) + b"IKCFG_ED"
INVENTORY = b"timers:posix_timers\ntimers:other\n"
FILES = {
    "kselftest-list.txt": INVENTORY,
    "run_kselftest.sh": b"#!/bin/sh\nexit 0\n",
    "kselftest/runner.sh": b"# runner fixture\n",
    "timers/posix_timers": b"an entire installed test body\n",
}
TOKEN = "0123456789abcdef" * 2
ADAPTER = Path(qemu_adapter.__file__).resolve()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def newc(*entries):
    result = bytearray()
    for ino, (name, mode, data) in enumerate([*entries, ("TRAILER!!!", 0, b"")], 1):
        name = name.encode() + b"\0"
        fields = (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0)
        result += b"070701" + "".join(f"{n:08x}" for n in fields).encode() + name
        result += b"\0" * (-len(result) % 4)
        result += data
        result += b"\0" * (-len(result) % 4)
    return bytes(result) + b"\0" * (-len(result) % 512)


DIR = stat.S_IFDIR | 0o755
FILE = stat.S_IFREG | 0o755
MANIFEST = "".join(f"{digest(data)}  {name}\n" for name, data in FILES.items()).encode()
BASE = newc((".", DIR, b""), ("bin", DIR, b""),
            ("bin/sh", stat.S_IFLNK | 0o777, b"busybox"), ("ksft.sha256", FILE, MANIFEST))
TESTS = newc(("ksft", DIR, b""), ("ksft/kselftest", DIR, b""), ("ksft/timers", DIR, b""),
             *(("ksft/" + name, FILE, data) for name, data in FILES.items()))


def completed(rc=0, token=TOKEN):
    return (b"KTAP version 1\r\n1..1\r\nnot ok 1 selftests: timers: posix_timers\r\n"
            + f"KSELFTEST-RC={rc}\r\n# KSELFTEST-DONE\r\nKSELFTEST-EXIT {token} 0\r\n".encode())


class CommonQemuTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.workspace = self.root / "recipe dir"
        self.other = self.root / "unrelated cwd"
        self.workspace.mkdir()
        self.other.mkdir()
        self.assets = self.workspace / "assets"
        self.assets.mkdir()
        self.recipe = self.workspace / "trial.json"
        self.call = self.root / "qemu-call.json"
        self.console = self.root / "console"
        self.qemu = self.assets / "qemu-system-riscv64"
        self.qemu.write_text(
            f"#!{sys.executable}\n"
            "import json, os, sys, time\nfrom pathlib import Path\n"
            f"call = Path({str(self.call)!r})\n"
            "tmp = call.with_suffix('.tmp')\n"
            "tmp.write_text(json.dumps(dict(argv=sys.argv[1:], pid=os.getpid(), pgid=os.getpgrp())))\n"
            "tmp.replace(call)\n"
            "mode = os.environ.get('KSLEDGER_TEST_MODE', '')\n"
            f"data = Path({str(self.console)!r}).read_bytes()\n"
            "if mode == 'split':\n"
            "    for byte in data: os.write(1, bytes([byte]))\n"
            "elif mode == 'stderr': os.write(2, data)\n"
            "elif mode == 'long': os.write(1, b'x' * (1024 * 1024) + b'\\n' + data)\n"
            "else: os.write(1, data)\n"
            "if mode == 'closed': os.close(1); os.close(2)\n"
            "if mode in ('sleep', 'closed'): time.sleep(30)\n"
            "sys.exit(1 if mode == 'crash' else 0)\n"
        )
        self.qemu.chmod(0o755)
        self.spec = {
            "id": "trial", "bind_guest": True, "scope": "timers:posix_timers",
            "paths": {"kernel": "assets/Image", "ramdisk": "assets/initrd.cpio",
                      "tests": "assets/tests.cpio", "config": "assets/config",
                      "inventory": "assets/inventory"},
            "env": {"qemu": "assets/qemu-system-riscv64", "qemu_sha256": digest(self.qemu.read_bytes()),
                    "firmware": "assets/opensbi.bin", "firmware_sha256": digest(b"firmware"),
                    "config_sha256": digest(CONFIG), "cpu": "rv64,v=true", "smp": 2,
                    "memory": "256M", "test_timeout": 0, "timeout": 3,
                    "tests_manifest_sha256": digest(MANIFEST),
                    "completion_token": TOKEN},
        }
        self.put("kernel", IMAGE)
        self.put("ramdisk", BASE + TESTS)
        self.put("tests", TESTS)
        self.put("config", CONFIG)
        self.put("inventory", INVENTORY)
        (self.assets / "opensbi.bin").write_bytes(b"firmware")
        self.console.write_bytes(completed(rc=1))
        self.env = dict(os.environ, KSLEDGER_RECIPE=str(self.recipe))
        self.env.pop("PYTHONPATH", None)
        self.env.pop("KSLEDGER_TEST_MODE", None)

    def put(self, asset, data, rehash=True):
        (self.workspace / self.spec["paths"][asset]).write_bytes(data)
        if rehash and asset in ("kernel", "ramdisk", "tests"):
            self.spec["env"][asset] = digest(data)

    def launch(self, argv=None, mode="", module=False):
        self.recipe.write_text(json.dumps(self.spec))
        if argv is None:
            scope = self.spec["scope"]
            argv = [] if scope == "full" else ["-t" if ":" in scope else "-c", scope]
        command = [sys.executable, "-B"]
        command += ["-m", "ksledger.qemu_adapter"] if module else [str(ADAPTER)]
        return subprocess.run(command + argv, cwd=ADAPTER.parent.parent if module else self.other,
                              env=dict(self.env, KSLEDGER_TEST_MODE=mode), capture_output=True, timeout=8)

    def rejected(self, message, **kwargs):
        result = self.launch(**kwargs)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(message.encode(), result.stderr)
        self.assertFalse(self.call.exists())

    def test_pinned_assets_resolve_from_recipe_not_working_directory(self):
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, self.console.read_bytes())
        args = json.loads(self.call.read_text())["argv"]
        for option, asset in (("-kernel", "kernel"), ("-initrd", "ramdisk")):
            self.assertEqual(args[args.index(option) + 1], str(self.workspace / self.spec["paths"][asset]))
        self.assertEqual(args[args.index("-bios") + 1], str(self.assets / "opensbi.bin"))
        self.assertNotIn("-virtfs", args)
        self.assertNotIn("-fsdev", args)

    def test_module_entrypoint_accepts_collection_and_full_scopes(self):
        for scope in ("full", "timers"):
            with self.subTest(scope=scope):
                self.spec["scope"] = scope
                result = self.launch(module=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_changed_pinned_artifacts_rejected_before_launch(self):
        for name in ("kernel", "ramdisk", "tests", "config"):
            with self.subTest(asset=name):
                path = self.workspace / self.spec["paths"][name]
                original = path.read_bytes()
                path.write_bytes(original + b"changed")
                self.rejected(f"{name} SHA-256 mismatch")
                path.write_bytes(original)
        for name, path in (("qemu", self.qemu), ("firmware", self.assets / "opensbi.bin")):
            with self.subTest(asset=name):
                original = path.read_bytes()
                path.write_bytes(original + b"changed")
                self.rejected(f"{name}_sha256 SHA-256 mismatch")
                path.write_bytes(original)

    def test_no_unpinned_binary_or_firmware_fallback(self):
        for field in ("qemu", "qemu_sha256", "firmware", "firmware_sha256"):
            with self.subTest(field=field):
                value = self.spec["env"].pop(field)
                self.rejected(f"env.{field}")
                self.spec["env"][field] = value

    def test_scope_must_match_recipe_and_installed_inventory(self):
        self.rejected("arguments do not match", argv=["-c", "timers"])
        self.spec["scope"] = "missing:entry"
        self.rejected("scope not in inventory")

    def test_test_timeout_must_not_be_a_shell_command(self):
        self.spec["env"]["test_timeout"] = "0; touch injected"
        self.rejected("env.test_timeout")
        self.assertFalse((self.other / "injected").exists())

    def test_exact_test_cpio_and_inventory_are_required(self):
        self.put("ramdisk", (BASE + TESTS).replace(b"entire installed", b"edited installed"))
        self.rejected("does not end with the exact tests CPIO")
        self.put("ramdisk", BASE + TESTS)
        self.put("inventory", b"timers:posix_timers\n")
        self.rejected("inventory differs from tests CPIO")

    def test_rehashed_config_must_still_match_kernel_ikconfig(self):
        changed = CONFIG + b"CONFIG_OTHER=y\n"
        self.put("config", changed)
        self.spec["env"]["config_sha256"] = digest(changed)
        self.rejected("config differs from kernel IKCONFIG")

    def test_raw_bytes_stderr_and_chunked_markers_are_preserved(self):
        raw = b"raw \xff\0\r\n" + completed(rc=99)
        self.console.write_bytes(raw)
        for mode in ("stderr", "split", "long"):
            with self.subTest(mode=mode):
                result = self.launch(mode=mode)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, (b"x" * (1024 * 1024) + b"\n" if mode == "long" else b"") + raw)

    def test_invalid_or_missing_guest_completion_fails_transport(self):
        good = completed()
        marker = f"KSELFTEST-EXIT {TOKEN} 0\r\n".encode()
        cases = {
            "missing": b"boot console\n",
            "wrong_token": completed(token="f" * 32),
            "duplicate": good + marker,
            "duplicate_at_eof": good + marker.rstrip(b"\r\n"),
            "overlong_marker": good + b"KSELFTEST-EXIT " + b"x" * 1024 + b"\n",
            "early": marker + good,
            "no_runner_rc": good.replace(b"KSELFTEST-RC=0\r\n", b""),
            "no_done": good.replace(b"# KSELFTEST-DONE\r\n", b""),
            "duplicate_done": good.replace(b"# KSELFTEST-DONE\r\n", b"# KSELFTEST-DONE\r\n" * 2),
            "preflight": f"KSELFTEST-PREFLIGHT-FAIL\nKSELFTEST-EXIT {TOKEN} 11\n".encode(),
        }
        for name, raw in cases.items():
            with self.subTest(case=name):
                self.console.write_bytes(raw)
                result = self.launch()
                self.assertEqual(result.returncode, 11, result.stderr)
                self.assertEqual(result.stdout, raw)

    def test_qemu_crash_is_not_success_even_after_valid_marker(self):
        result = self.launch(mode="crash")
        self.assertEqual(result.returncode, 11)

    def test_real_timeout_kills_and_reaps_qemu_even_after_console_eof(self):
        self.spec["env"]["timeout"] = 1
        self.console.write_bytes(b"partial boot evidence\xff\n")
        for mode in ("sleep", "closed"):
            with self.subTest(mode=mode):
                result = self.launch(mode=mode)
                self.assertEqual(result.returncode, 124, result.stderr)
                self.assertEqual(result.stdout, self.console.read_bytes())
                pid = json.loads(self.call.read_text())["pid"]
                with self.assertRaises(ProcessLookupError):
                    os.kill(pid, 0)

    def test_full_manifest_digest_is_required_before_launch(self):
        del self.spec["env"]["tests_manifest_sha256"]
        self.rejected("env.tests_manifest_sha256")

    def test_collector_process_group_includes_qemu(self):
        self.spec["env"]["timeout"] = 30
        self.recipe.write_text(json.dumps(self.spec))
        proc = subprocess.Popen([sys.executable, "-B", str(ADAPTER), "-t", self.spec["scope"]],
                                cwd=self.other, env=dict(self.env, KSLEDGER_TEST_MODE="sleep"),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            deadline = time.monotonic() + 3
            while not self.call.exists():
                if time.monotonic() >= deadline:
                    self.fail("QEMU fixture did not start")
                time.sleep(0.01)
            info = json.loads(self.call.read_text())
            self.assertEqual(info["pgid"], proc.pid)
            proc.send_signal(signal.SIGTERM)
            proc.communicate(timeout=3)
            self.assertEqual(proc.returncode, 11)
            with self.assertRaises(ProcessLookupError):
                os.kill(info["pid"], 0)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate(timeout=3)


class GuestControlTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which("cc")
        if compiler is None:
            raise unittest.SkipTest("A native C compiler is needed for guest timeout coverage")
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.timeout_binary = Path(tmp.name) / "timeout"
        subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra",
                        str(ADAPTER.with_name("guest_timeout.c")), "-o", str(cls.timeout_binary)],
                       check=True, capture_output=True, timeout=30)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = {"scope": "timers:posix_timers", "env": {
            "completion_token": TOKEN, "config_sha256": digest(CONFIG), "test_timeout": 0,
            "tests_manifest_sha256": digest(MANIFEST),
        }}
        self.hashes = {name: digest(FILES[name]) for name in qemu_adapter.GUEST_FILES}
        (self.root / "ksft.sha256").write_bytes(MANIFEST)

    def test_generated_guest_scripts_are_posix_shell_syntax(self):
        qemu_adapter.write_control(self.root, self.spec, self.hashes, timeout_binary=self.timeout_binary)
        for path in (self.root / "init", self.root / "ksledger/arguments"):
            with self.subTest(script=path.name):
                result = subprocess.run(["sh", "-n", str(path)], capture_output=True, timeout=3)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_scope_quoting_cannot_execute_shell_metacharacters(self):
        injected = self.root / "injected"
        scope = "timers:entry'; touch " + shlex.quote(str(injected)) + "; $(touch injected); #"
        self.spec["scope"] = scope
        qemu_adapter.write_control(self.root, self.spec, self.hashes, timeout_binary=self.timeout_binary)
        runner = self.root / "record.py"
        runner.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n")
        script = (". " + shlex.quote(str(self.root / "ksledger/arguments")) + "; "
                  + shlex.join([sys.executable, str(runner)]) + ' "$@"')
        result = subprocess.run(["sh", "-c", script], cwd=self.root, capture_output=True, timeout=3)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), ["-t", scope, "-o", "0"])
        self.assertFalse(injected.exists())


    def test_missing_full_manifest_digest_is_rejected(self):
        del self.spec["env"]["tests_manifest_sha256"]
        with self.assertRaisesRegex(ValueError, "env.tests_manifest_sha256"):
            qemu_adapter.write_control(self.root, self.spec, self.hashes, timeout_binary=self.timeout_binary)

    def test_missing_full_manifest_file_is_rejected(self):
        (self.root / "ksft.sha256").unlink()
        with self.assertRaises(FileNotFoundError):
            qemu_adapter.write_control(self.root, self.spec, self.hashes, timeout_binary=self.timeout_binary)

    def test_changed_full_manifest_is_rejected(self):
        manifest = b"not the pinned manifest\n"
        (self.root / "ksft.sha256").write_bytes(manifest)
        self.spec["env"]["tests_manifest_sha256"] = digest(b"original")
        with self.assertRaisesRegex(ValueError, "tests_manifest_sha256 SHA-256 mismatch"):
            qemu_adapter.write_control(self.root, self.spec, self.hashes, timeout_binary=self.timeout_binary)

    def run_timeout(self, *args):
        return subprocess.run([str(self.timeout_binary), *args],
                              capture_output=True, timeout=3)

    def test_installed_timeout_is_native_and_expires(self):
        qemu_adapter.write_control(self.root, self.spec, self.hashes, timeout_binary=self.timeout_binary)
        result = subprocess.run([str(self.root / "ksledger/timeout"), ".05s", "sleep", "10"],
                                capture_output=True, timeout=3)
        self.assertEqual(result.returncode, 124, result.stderr)

    def test_application_exit_status_is_not_mistaken_for_expiry(self):
        for status in (0, 7, 124, 137, 143):
            with self.subTest(status=status):
                result = self.run_timeout("2", "sh", "-c", f"exit {status}")
                self.assertEqual(result.returncode, status, result.stderr)

    def test_signal_death_before_deadline_is_preserved(self):
        for signum in (signal.SIGTERM, signal.SIGKILL):
            with self.subTest(signal=signum):
                result = self.run_timeout("2", "sh", "-c", f"kill -{signum.value} $$")
                self.assertEqual(result.returncode, 128 + signum, result.stderr)

    def test_foreground_zero_and_duration_suffixes(self):
        for duration in ("0", "0s", "0m", "0h", "0d"):
            with self.subTest(duration=duration):
                result = self.run_timeout("--foreground", duration, "sh", "-c", "sleep .05; exit 7")
                self.assertEqual(result.returncode, 7, result.stderr)
        for duration in (".05s", ".001m", ".00002h", ".000001d"):
            with self.subTest(duration=duration):
                result = self.run_timeout("--foreground", duration, "sleep", "10")
                self.assertEqual(result.returncode, 124, result.stderr)

    def test_foreground_keeps_callers_process_group(self):
        for options in ((), ("--foreground",)):
            with self.subTest(options=options):
                result = self.run_timeout(*options, "0", sys.executable, "-c",
                                          "import os; print(os.getpgrp())")
                self.assertEqual(result.returncode, 0, result.stderr)
                if options:
                    self.assertEqual(int(result.stdout), os.getpgrp())
                else:
                    self.assertNotEqual(int(result.stdout), os.getpgrp())

    def test_nested_official_runner_style_timeouts(self):
        for inner_duration, command, expected in ((".05", "exec sleep 10", 124),
                                                  ("0", "exit 143", 143),
                                                  ("0", "exit 7", 7)):
            with self.subTest(duration=inner_duration, command=command):
                result = self.run_timeout("--foreground", "2", "sh", "-c",
                                          '"$1" --foreground "$2" sh -c "$3"',
                                          "runner", str(self.timeout_binary), inner_duration, command)
                self.assertEqual(result.returncode, expected, result.stderr)

    def test_invalid_arguments_and_exec_errors(self):
        for args in (("-1", "true"), ("nonsense", "true"), ("--unknown", "1", "true"),
                     ("1",), ("-s", "INVALID", "1", "true")):
            with self.subTest(args=args):
                self.assertEqual(self.run_timeout(*args).returncode, 125)
        self.assertEqual(self.run_timeout("1", str(self.root / "absent")).returncode, 127)
        denied = self.root / "denied"
        denied.write_text("#!/bin/sh\nexit 0\n")
        self.assertEqual(self.run_timeout("1", str(denied)).returncode, 126)

    def test_signal_option_and_kill_after(self):
        result = self.run_timeout("-s", "KILL", ".05", "sleep", "10")
        self.assertEqual(result.returncode, 137, result.stderr)
        result = self.run_timeout("-k", ".05", ".1", "sh", "-c",
                                  "trap '' TERM; exec sleep 10")
        self.assertEqual(result.returncode, 137, result.stderr)

    def test_deadline_reaps_command_and_descendants(self):
        pids = self.root / "pids"
        result = self.run_timeout("-k", ".05", ".2", "sh", "-c",
                                  'sleep 10 & echo "$$ $!" > "$1"; wait', "child", str(pids))
        self.assertEqual(result.returncode, 124, result.stderr)
        for pid in map(int, pids.read_text().split()):
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_nested_process_groups_are_cleaned_up(self):
        pidfile = self.root / "nested-pid"
        result = self.run_timeout(".2", str(self.timeout_binary), "0", "sh", "-c",
                                  'echo $$ > "$1"; exec sleep 10', "child", str(pidfile))
        self.assertEqual(result.returncode, 124, result.stderr)
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pidfile.read_text()), 0)

    def test_cancellation_is_forwarded_and_reaped(self):
        ready = self.root / "ready"
        proc = subprocess.Popen([str(self.timeout_binary), "-k", ".05", "0", "sh", "-c",
                                 'echo $$ > "$1"; exec sleep 10', "child", str(ready)])
        try:
            deadline = time.monotonic() + 2
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(.005)
            self.assertTrue(ready.exists(), "command never started")
            proc.terminate()
            self.assertEqual(proc.wait(timeout=3), 143)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(ready.read_text()), 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)


if __name__ == "__main__":
    unittest.main()
