"""Boot a pinned RV64 virt recipe and preserve its unmodified serial evidence."""

import hashlib
import json
import os
import re
import selectors
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

# The CLI deliberately invokes this absolute file from the caller's directory.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ksledger.qemu_binding import (
    GUEST_FILES,
    kernel_config,
    read_tests,
    require,
    verify_digest,
    verify_initrd,
)


_TIMEOUT = """#!/bin/sh
# Installed only for BusyBox: GNU timeout is left untouched.
if [ "${1-}" = --foreground ]; then shift; fi
case "${1-}" in
    0|0s|0m|0h|0d) shift; exec "$@" ;;
esac
exec "$KSLEDGER_BUSYBOX" timeout "$@"
"""

_INIT = """#!/bin/sh
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export HOME=/root
shutdown()
{
    poweroff -f
    while :; do sleep 3600; done
}
failed()
{
    trap - 0
    printf '\\nKSELFTEST-PREFLIGHT-FAIL\\nKSELFTEST-EXIT TOKEN 11\\n'
    shutdown
}
trap failed 0
mkdir -p /proc /sys /dev /tmp /run /root /usr/bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
mount -t tmpfs -o mode=1777 tmpfs /tmp
mount -t tmpfs -o mode=1777 tmpfs /dev/shm
mount -t tmpfs tmpfs /run
ln -s /proc/self/fd /dev/fd
ln -s /proc/self/fd/0 /dev/stdin
ln -s /proc/self/fd/1 /dev/stdout
ln -s /proc/self/fd/2 /dev/stderr
if grep -qw cgroup2 /proc/filesystems; then
    mkdir -p /sys/fs/cgroup
    mount -t cgroup2 none /sys/fs/cgroup
fi
if grep -qw debugfs /proc/filesystems; then
    mount -t debugfs debugfs /sys/kernel/debug
fi
gzip -dc /proc/config.gz > /tmp/ksledger.config
printf 'IKCONFIG_SHA256 '
sha256sum /tmp/ksledger.config
sha256sum -c /ksledger/config.sha256
cd /ksft
sha256sum -c /ksledger/controls.sha256
sha256sum -c /ksledger/manifest.sha256
sha256sum -c /ksft.sha256
timeout_command=$(command -v timeout)
case "$("$timeout_command" --help 2>&1)" in
    *BusyBox*)
        KSLEDGER_BUSYBOX=$(command -v busybox)
        export KSLEDGER_BUSYBOX
        rm -f /usr/bin/timeout
        cp /ksledger/timeout /usr/bin/timeout
        ;;
    *)
        if [ ! -x /usr/bin/timeout ]; then
            ln -s "$timeout_command" /usr/bin/timeout
        fi
        ;;
esac
printf 'INSTALLED_BEGIN\\n'
/ksft/run_kselftest.sh -l </dev/null
printf 'INSTALLED_END\\n'
. /ksledger/arguments
rc=0
/ksft/run_kselftest.sh "$@" </dev/null || rc=$?
trap - 0
printf '\\nKSELFTEST-RC=%d\\n# KSELFTEST-DONE\\n' "$rc"
printf 'KSELFTEST-EXIT TOKEN 0\\n'
shutdown
"""


def _digest(value, name):
    require(isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value),
            f"env.{name} must be a SHA-256 digest")
    return value.lower()


def _integer(value, name, minimum):
    require(not isinstance(value, bool) and isinstance(value, (int, str))
            and re.fullmatch(r"[0-9]+", str(value)) and int(value) >= minimum,
            f"env.{name} must be an integer >= {minimum}")
    return int(value)


def _text(value, name):
    require(isinstance(value, str) and value.strip() and not any(c in value for c in "\0\r\n"),
            f"{name} must be a nonempty single-line string")
    return value


def _scope_args(spec):
    scope = _text(spec.get("scope"), "scope")
    return [] if scope == "full" else ["-t" if ":" in scope else "-c", scope]


def _token(env):
    token = env.get("completion_token")
    require(isinstance(token, str) and re.fullmatch(r"[0-9a-fA-F]{32,128}", token),
            "env.completion_token must contain 32 to 128 hexadecimal characters")
    return token


def write_control(root: Path, spec: dict, hashes: dict) -> None:
    """Write the guest control overlay; preserve the builder's full manifest.

    The builder supplies /ksft.sha256 and env.tests_manifest_sha256 together.
    Its entries name regular files relative to /ksft, in sha256sum format.
    """
    env = spec["env"]
    token = _token(env)
    config_digest = _digest(env.get("config_sha256"), "config_sha256")
    manifest_digest = _digest(env.get("tests_manifest_sha256"), "tests_manifest_sha256")
    with (root / "ksft.sha256").open("rb") as manifest:
        verify_digest(manifest, manifest_digest, "tests_manifest_sha256")
    args = [*_scope_args(spec), "-o", str(_integer(env.get("test_timeout"), "test_timeout", 0))]
    control = root / "ksledger"
    control.mkdir(parents=True)
    (control / "arguments").write_text("set -- " + shlex.join(args) + "\n", encoding="utf-8")
    (control / "config.sha256").write_text(f"{config_digest}  /tmp/ksledger.config\n", encoding="ascii")
    (control / "controls.sha256").write_text(
        "".join(f"{_digest(hashes.get(name), name)}  {name}\n" for name in GUEST_FILES),
        encoding="ascii",
    )
    (control / "manifest.sha256").write_text(f"{manifest_digest}  /ksft.sha256\n", encoding="ascii")
    (control / "timeout").write_text(_TIMEOUT, encoding="ascii")
    (control / "timeout").chmod(0o755)
    (root / "init").write_text(_INIT.replace("TOKEN", token), encoding="ascii")
    (root / "init").chmod(0o755)


def _preflight(recipe: Path, argv: list[str]):
    recipe = recipe.resolve()
    spec = json.loads(recipe.read_bytes())
    require(isinstance(spec, dict) and spec.get("bind_guest") is True,
            "QEMU capture requires bind_guest")
    env = spec["env"]
    require(isinstance(env, dict) and isinstance(spec["paths"], dict), "invalid recipe env or paths")
    require(argv == _scope_args(spec), "runner arguments do not match the recipe scope")
    token = _token(env)
    timeout = _integer(env.get("timeout"), "timeout", 1)
    _integer(env.get("test_timeout"), "test_timeout", 0)
    smp = _integer(env.get("smp"), "smp", 1)
    cpu = _text(env.get("cpu"), "env.cpu")
    memory = _text(env.get("memory"), "env.memory")
    paths = {name: (recipe.parent / _text(value, f"paths.{name}")).resolve()
             for name, value in spec["paths"].items()}
    qemu = (recipe.parent / _text(env.get("qemu"), "env.qemu")).resolve()
    firmware = (recipe.parent / _text(env.get("firmware"), "env.firmware")).resolve()
    with qemu.open("rb") as binary, firmware.open("rb") as bios:
        verify_digest(binary, env.get("qemu_sha256"), "qemu_sha256")
        verify_digest(bios, env.get("firmware_sha256"), "firmware_sha256")
    require(os.access(qemu, os.X_OK), "QEMU binary is not executable")
    config = paths["config"].read_bytes()
    require(hashlib.sha256(config).hexdigest() == _digest(env.get("config_sha256"), "config_sha256"),
            "config SHA-256 mismatch")
    require({b"CONFIG_IKCONFIG=y", b"CONFIG_IKCONFIG_PROC=y"} <= set(config.splitlines()),
            "config must enable CONFIG_IKCONFIG and CONFIG_IKCONFIG_PROC")
    _digest(env.get("tests_manifest_sha256"), "tests_manifest_sha256")
    with (paths["kernel"].open("rb") as kernel, paths["ramdisk"].open("rb") as ramdisk,
          paths["tests"].open("rb") as tests):
        for name, src in (("kernel", kernel), ("ramdisk", ramdisk), ("tests", tests)):
            verify_digest(src, env.get(name), name)
        kernel_config(kernel, config)
        verify_initrd(ramdisk, tests)
        inventory, _ = read_tests(tests)
    require(inventory == paths["inventory"].read_bytes(), "inventory differs from tests CPIO")
    if "expected_inventory" in paths:
        require(inventory == paths["expected_inventory"].read_bytes(),
                "expected inventory differs from tests CPIO")
    registered = [line.strip() for line in inventory.decode("utf-8").splitlines()
                  if line.strip() and not line.lstrip().startswith("#")]
    require(any(spec["scope"] in ("full", item, item.partition(":")[0]) for item in registered),
            "scope not in inventory")
    command = [str(qemu), "-machine", "virt", "-cpu", cpu, "-smp", str(smp), "-m", memory,
               "-nographic", "-monitor", "none", "-nic", "none", "-no-reboot",
               "-bios", str(firmware), "-kernel", str(paths["kernel"]),
               "-initrd", str(paths["ramdisk"]),
               "-append", "console=ttyS0 earlycon rdinit=/init panic=1 quiet"]
    return command, token, timeout


class _Completion:
    """Observe bounded marker lines, without normalizing the recorded bytes."""

    def __init__(self, token):
        self.token = token.encode("ascii")
        self.pending = bytearray()
        self.discard = False
        self.invalid = False
        self.exits = 0
        self.rcs = 0
        self.done = 0

    def _line(self, line):
        line = line.rstrip(b"\r")
        if line.startswith(b"KSELFTEST-EXIT"):
            self.exits += 1
            if (line != b"KSELFTEST-EXIT " + self.token + b" 0"
                    or self.rcs != 1 or self.done != 1):
                self.invalid = True
        elif line.startswith(b"KSELFTEST-RC="):
            self.rcs += 1
            match = re.fullmatch(rb"KSELFTEST-RC=([0-9]{1,3})", line)
            if not match or int(match[1]) > 255 or self.done or self.exits:
                self.invalid = True
        elif line == b"# KSELFTEST-DONE":
            self.done += 1
            if self.rcs != 1 or self.exits:
                self.invalid = True
        elif line.startswith(b"KSELFTEST-PREFLIGHT-FAIL"):
            self.invalid = True

    def feed(self, data):
        # A test can print arbitrarily long lines; only protocol lines need buffering.
        for part in data.splitlines(keepends=True):
            ended = part.endswith(b"\n")
            if not self.discard:
                if len(self.pending) + len(part) <= 512:
                    self.pending.extend(part)
                    if ended:
                        self._line(bytes(self.pending[:-1]))
                else:
                    prefix = (bytes(self.pending) + part[:32])[:32]
                    if prefix.startswith((b"KSELFTEST-EXIT", b"KSELFTEST-RC=",
                                          b"# KSELFTEST-DONE", b"KSELFTEST-PREFLIGHT-FAIL")):
                        self.invalid = True
                    self.discard = True
            if ended:
                self.pending.clear()
                self.discard = False

    def valid(self):
        if self.pending and not self.discard:
            self._line(bytes(self.pending))
            self.pending.clear()
        return not self.invalid and self.exits == self.rcs == self.done == 1


def _stream(command, token, timeout):
    completion = _Completion(token)
    deadline = time.monotonic() + timeout
    # Keep QEMU in the collector's process group: its outer SIGKILL must also
    # reach QEMU. QEMU does not fork; our own deadline kills and reaps it below.
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, bufsize=0) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                while selector.get_map():
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(command, timeout)
                    for key, _ in selector.select(remaining):
                        data = os.read(key.fd, 64 * 1024)
                        if not data:
                            selector.unregister(key.fileobj)
                            continue
                        sys.stdout.buffer.write(data)
                        sys.stdout.buffer.flush()
                        completion.feed(data)
            rc = proc.wait(timeout=max(0, deadline - time.monotonic()))
            if rc or not completion.valid():
                print(f"QEMU did not deliver a unique valid guest completion (QEMU exit {rc})",
                      file=sys.stderr)
                return 11
            return 0
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            # Preserve bytes already emitted before SIGKILL, including partial lines.
            while data := proc.stdout.read(64 * 1024):
                sys.stdout.buffer.write(data)
                sys.stdout.buffer.flush()
            print("QEMU timed out", file=sys.stderr)
            return 124
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


class _Interrupted(Exception):
    """Cancellation must not be swallowed as a retryable selector EINTR."""


def _interrupted(signum, frame):
    raise _Interrupted(f"QEMU adapter interrupted by signal {signum}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    previous = {}
    try:
        recipe = _text(os.environ.get("KSLEDGER_RECIPE"), "KSLEDGER_RECIPE")
        command, token, timeout = _preflight(Path(recipe), argv)
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous[signum] = signal.signal(signum, _interrupted)
        return _stream(command, token, timeout)
    except _Interrupted as exc:
        print(str(exc), file=sys.stderr)
        return 11
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"QEMU adapter: {exc}", file=sys.stderr)
        return 2
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    sys.exit(main())
