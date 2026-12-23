"""Build and seal local-source RV64/QEMU inputs without running guest programs."""

import gzip
import hashlib
import json
import os
import posixpath
import re
import secrets
import shlex
import shutil
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import zlib
from collections import deque
from contextlib import nullcontext
from pathlib import Path

from . import qemu_binding as binding
from . import store


class BuildError(ValueError):
    """A preparation failed; the attempt's build log remains available."""


KERNEL_CONFIG = dict.fromkeys(
    (
        "64BIT", "MMU", "BLK_DEV_INITRD", "IKCONFIG", "IKCONFIG_PROC", "PROC_FS",
        "SYSFS", "OF", "DEVTMPFS", "DEVTMPFS_MOUNT", "TMPFS", "BINFMT_ELF",
        "BINFMT_SCRIPT", "TTY", "SERIAL_8250", "SERIAL_8250_CONSOLE",
        "SERIAL_OF_PLATFORM", "PRINTK",
    ),
    "y",
)
KERNEL_CONFIG["INITRAMFS_SOURCE"] = '""'
BUSYBOX_CONFIG = dict.fromkeys(
    (
        "STATIC", "ASH", "SH_IS_ASH", "SHA256SUM", "FEATURE_MD5_SHA1_SUM_CHECK",
        "FEATURE_READLINK_FOLLOW", "MOUNT", "UMOUNT", "GUNZIP",
        "GZIP", "READLINK", "MKDIR", "LN", "SED", "GREP", "HEAD", "POWEROFF",
        "TIMEOUT", "PRINTF", "CAT", "SLEEP", "SETSID", "FIND", "XARGS", "AWK",
        "CUT", "TR", "SORT", "WC", "RM", "CP", "MV", "TEST", "KILL", "CHMOD",
        "TOUCH", "DATE", "DMESG", "PS", "UNAME", "ENV", "DD",
    ),
    "y",
)
CONFIG_LINE = re.compile(r"(?:CONFIG_(\w+)=(.*)|# CONFIG_(\w+) is not set)")
BLOCK = 128 * 1024
FIRMWARE = "opensbi-riscv64-generic-fw_dynamic.bin"


def _need(condition, message):
    if not condition:
        raise BuildError(message)


def _tool(name):
    found = shutil.which(name)
    _need(found, f"missing host build dependency: {name}; install it or fix PATH/cross_compile")
    return str(Path(found).resolve())


class _Log:
    def __init__(self, file):
        self.file = file
        self.env = os.environ.copy()
        # Ambient make settings must not silently turn a build into a dry run,
        # change the output tree, or hide a failing target.
        for key in ("MAKEFLAGS", "MFLAGS", "KBUILD_OUTPUT", "KCONFIG_CONFIG"):
            self.env.pop(key, None)
        self.env["LC_ALL"] = "C"

    def note(self, text):
        self.file.write(text + "\n")
        self.file.flush()
        print(text, file=sys.stderr, flush=True)

    def run(self, argv, *, cwd=None, capture=False, optional=False):
        argv = [str(arg) for arg in argv]
        self.note(f"$ {shlex.join(argv)}" + (f"  [cwd={cwd}]" if cwd else ""))
        chunks = [] if capture else None
        try:
            with subprocess.Popen(
                argv, cwd=cwd, env=self.env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
            ) as child:
                try:
                    while block := child.stdout.read1(BLOCK):
                        text = block.decode("utf-8", errors="replace")
                        self.file.write(text)
                        self.file.flush()
                        sys.stderr.write(text)
                        sys.stderr.flush()
                        if capture:
                            chunks.append(text)
                    status = child.wait()
                except BaseException:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
                    raise
        except OSError as exc:
            raise BuildError(f"cannot execute {argv[0]}: {exc}") from exc
        if status and not optional:
            raise BuildError(f"build command failed (exit {status}): {shlex.join(argv)}")
        if status:
            return None
        return "".join(chunks) if capture else ""


def _source(path, label, required):
    path = Path(path).expanduser().resolve(strict=True)
    _need(path.is_dir(), f"{label} must be a source directory: {path}")
    for name in required:
        _need((path / name).is_file(), f"{label} source is missing {name}: {path}")
    return path


def _output(source, explicit, workdir, kind, log):
    if explicit is not None:
        output = Path(explicit).expanduser().resolve()
    elif (source / ".config").is_file():
        output = source
    elif (source / "build/.config").is_file() or (
        kind == "qemu" and (source / "build/build.ninja").is_file()
    ):
        output = source / "build"
    else:
        key = hashlib.sha256(os.fsencode(source)).hexdigest()[:16]
        output = workdir / ".build" / f"{kind}-{key}"
    if kind in {"kernel", "busybox"} and output != source and (source / ".config").exists():
        raise BuildError(
            f"configured in-source {kind} cannot use a separate output directory; "
            f"omit --{kind}-build or use a clean separate source tree (the source will not be cleaned)"
        )
    output.mkdir(parents=True, exist_ok=True)
    log.note(f"{kind}: incremental build output {output}; configuration/build files here may change")
    return output


def _config_values(path):
    values = {}
    for line in path.read_text().splitlines():
        if match := CONFIG_LINE.fullmatch(line):
            values[match[1] or match[3]] = match[2] if match[1] else "n"
    return values


def _set_config(path, changes):
    original = path.read_text()
    lines = []
    remaining = dict(changes)
    for line in original.splitlines():
        match = CONFIG_LINE.fullmatch(line)
        name = (match[1] or match[3]) if match else None
        if name in changes:
            if name not in remaining:
                continue
            value = remaining.pop(name)
            line = f"# CONFIG_{name} is not set" if value == "n" else f"CONFIG_{name}={value}"
        lines.append(line)
    for name, value in remaining.items():
        lines.append(f"# CONFIG_{name} is not set" if value == "n" else f"CONFIG_{name}={value}")
    updated = "\n".join(lines) + "\n"
    if updated != original:
        path.write_text(updated)


def _fragment(path):
    changes = {}
    for line in path.read_text().splitlines():
        if match := CONFIG_LINE.fullmatch(line):
            changes[match[1] or match[3]] = match[2] if match[1] else "n"
        else:
            _need(not line.strip() or line.lstrip().startswith("#"), f"invalid config fragment line in {path}: {line}")
    return changes


def _require_config(path, expected):
    actual = _config_values(path)
    missing = [f"CONFIG_{key}={value}" for key, value in expected.items() if actual.get(key) != value]
    _need(not missing, f"required boot/control configuration did not resolve in {path}: {', '.join(missing)}")


def _cross_prefix(prefix):
    if os.path.dirname(prefix):
        return os.path.abspath(os.path.expanduser(prefix)) + (os.sep if prefix.endswith(os.sep) else "")
    return prefix


def _make(source, output, cross):
    return ["make", "-C", str(source), *([f"O={output}"] if source != output else []),
            "ARCH=riscv", f"CROSS_COMPILE={_cross_prefix(cross)}"]


def _kernel(source, output, args, destination, log):
    command = _make(source, output, args.cross_compile)
    config = output / ".config"
    initial = getattr(args, "config", None)
    if initial is not None:
        initial = Path(initial).expanduser().resolve(strict=True)
        _need(not config.exists() or initial == config.resolve(), "--config is an initial configuration; output is already configured")
        if initial != config.resolve():
            shutil.copyfile(initial, config)
            log.note(f"Initialized {config} from {initial}")
    if not config.is_file():
        log.run([*command, "defconfig"])
    log.note(f"Updating required boot configuration in {config}; previous SHA256 {binding.sha(config)}")
    log.note("Required kernel settings: " + " ".join(f"CONFIG_{key}={value}" for key, value in KERNEL_CONFIG.items()))
    for fragment in getattr(args, "fragment", []) or []:
        fragment = Path(fragment).expanduser().resolve(strict=True)
        log.note(f"Merging requested fragment {fragment}")
        _set_config(config, _fragment(fragment))
    _set_config(config, KERNEL_CONFIG)
    log.run([*command, "olddefconfig"])
    _require_config(config, KERNEL_CONFIG)
    log.run([*command, f"-j{args.jobs}", "Image", "headers"])
    shutil.copyfile(output / "arch/riscv/boot/Image", destination / "Image")
    shutil.copyfile(config, destination / "config.txt")
    with (destination / "Image").open("rb") as image:
        binding.kernel_config(image, (destination / "config.txt").read_bytes())
    version = (output / "include/config/kernel.release").read_text().strip()
    _need(version, "built kernel has an empty kernel.release")
    return version


def _timeout(compiler, destination, log):
    log.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-static",
             Path(__file__).with_name("guest_timeout.c"), "-o", destination])
    _need(_elf(destination), "guest timeout helper is not an RV64 executable")
    return destination


def _busybox(source, output, args, staging, log):
    command = _make(source, output, args.cross_compile)
    config = output / ".config"
    if not config.is_file():
        log.run([*command, "defconfig"])
    previous = _config_values(config)
    changes = dict(BUSYBOX_CONFIG)
    for key in ("TC", "SHA1_HWACCEL", "SHA256_HWACCEL", "SH_IS_HUSH", "SH_IS_NONE",
                "INSTALL_APPLET_HARDLINKS", "INSTALL_APPLET_SCRIPT_WRAPPERS"):
        if key in previous:
            changes[key] = "n"
    for key in ("STATIC_LIBGCC", "INSTALL_APPLET_SYMLINKS"):
        if key in previous:
            changes[key] = "y"
    log.note(f"Updating static BusyBox/control applets in {config}; previous SHA256 {binding.sha(config)}")
    log.note("BusyBox settings: " + " ".join(f"CONFIG_{key}={value}" for key, value in changes.items()))
    _set_config(config, changes)
    log.run([*command, "oldconfig"])
    _require_config(config, BUSYBOX_CONFIG)
    log.run([*command, f"-j{args.jobs}", f"CONFIG_PREFIX={staging}", "install"])
    _need((staging / "bin/busybox").is_file(), "BusyBox install did not produce bin/busybox")
    for name in ("dev", "proc", "sys", "etc", "lib", "root", "tmp", "usr/bin"):
        (staging / name).mkdir(parents=True, exist_ok=True)
    (staging / "tmp").chmod(0o1777)


def _qemu(path, explicit, workdir, log, *, jobs=1):
    path = Path(path).expanduser().resolve(strict=True)
    source = None
    output = None
    if path.is_dir():
        source = _source(path, "QEMU", ("configure",))
        output = _output(source, explicit, workdir, "qemu", log)
        _tool("ninja")
        if not (output / "build.ninja").is_file():
            log.run([str(source / "configure"), "--target-list=riscv64-softmmu",
                     "--disable-docs", "--disable-slirp", "--disable-virtfs"], cwd=output)
        log.run(["ninja", f"-j{jobs}", "qemu-system-riscv64"], cwd=output)
        path = output / "qemu-system-riscv64"
    else:
        _need(explicit is None, "--qemu-build requires a QEMU source directory, not an executable")
    _need(path.is_file() and os.access(path, os.X_OK), f"QEMU executable is unavailable: {path}")
    version = log.run([path, "--version"], capture=True).splitlines()
    _need(version, f"QEMU executable reported no version: {path}")
    return path.resolve(), source, output, version[0]


def _firmware(explicit, executable, source=None, output=None):
    if explicit is not None:
        candidates = [Path(explicit).expanduser().resolve(strict=True)]
    else:
        candidates = [directory / "pc-bios" / FIRMWARE for directory in (source, output, executable.parent) if directory]
        candidates.extend(directory / "share/qemu" / FIRMWARE for directory in (
            executable.parent.parent, Path("/usr"), Path("/usr/local"),
        ))
    for path in candidates:
        if path.is_file() and path.stat().st_size:
            return path.resolve()
    raise BuildError("OpenSBI firmware not found; pass --firmware with the RV64 fw_dynamic binary")


def _walk(root):
    with os.scandir(root) as entries:
        children = sorted(entries, key=lambda entry: entry.name)
    for entry in children:
        path = Path(entry.path)
        yield path
        if entry.is_dir(follow_symlinks=False):
            yield from _walk(path)


def _pack_tree(root, archive, *, prefix="", manifest=None):
    """Write one newc segment, streaming regular files once (no host cpio needed)."""
    with (manifest.open("w", encoding="utf-8") if manifest is not None else nullcontext()) as checksums, archive.open("wb") as out:
        inode = 0

        def member(name, mode, size, source=None, payload=b""):
            nonlocal inode
            inode += 1
            encoded = os.fsencode(name) + b"\0"
            _need(len(encoded) <= 4096, f"archive pathname is too long: {name}")
            fields = (inode, mode, 0, 0, 1, 0, size, 0, 0, 0, 0, len(encoded), 0)
            _need(all(value <= 0xffffffff for value in fields), f"file exceeds newc limits: {name}")
            out.write(b"070701" + b"".join(f"{value:08x}".encode() for value in fields) + encoded)
            out.write(b"\0" * (-out.tell() % 4))
            digest = hashlib.sha256() if manifest is not None and source is not None else None
            if source is not None:
                with source.open("rb") as stream:
                    remaining = size
                    while remaining:
                        block = stream.read(min(remaining, BLOCK))
                        _need(block, f"file changed while packing: {source}")
                        remaining -= len(block)
                        out.write(block)
                        if digest is not None:
                            digest.update(block)
                if digest is not None:
                    relative = source.relative_to(root).as_posix()
                    _need(not any(char in relative for char in "\n\r\\"), f"unsupported checksum manifest filename: {relative!r}")
                    checksums.write(f"{digest.hexdigest()}  {relative}\n")
            else:
                out.write(payload)
            out.write(b"\0" * (-out.tell() % 4))

        if prefix:
            member(prefix, stat.S_IFDIR | 0o755, 0)
        for path in _walk(root):
            info = path.lstat()
            relative = path.relative_to(root).as_posix()
            name = f"{prefix}/{relative}" if prefix else relative
            if stat.S_ISDIR(info.st_mode):
                member(name, info.st_mode, 0)
            elif stat.S_ISREG(info.st_mode):
                member(name, info.st_mode, info.st_size, source=path)
            elif stat.S_ISLNK(info.st_mode):
                target = os.fsencode(os.readlink(path))
                member(name, info.st_mode, len(target), payload=target)
            else:
                raise BuildError(f"unsupported installed file type: {path}")
        member("TRAILER!!!", 0, 0)
        out.write(b"\0" * (-out.tell() % 512))


def _base_ramdisk(source, destination):
    """Normalize, but never extract, trusted newc or gzip(newc) input."""
    with source.open("rb") as src, destination.open("wb") as out:
        magic = src.read(6)
        src.seek(0)
        if magic.startswith(b"\x1f\x8b"):
            try:
                with gzip.GzipFile(fileobj=src) as unpacked:
                    shutil.copyfileobj(unpacked, out, BLOCK)
            except (OSError, EOFError, zlib.error) as exc:
                raise BuildError(f"invalid gzip ramdisk {source}: {exc}") from exc
        else:
            _need(magic == b"070701", "base ramdisk must be uncompressed newc or gzip-compressed newc")
            shutil.copyfileobj(src, out, BLOCK)
        out.write(b"\0" * (-out.tell() % 4))
    with destination.open("rb") as normalized:
        binding.scan_cpio(normalized, destination.stat().st_size, suite=False)


def _base_layout(archive):
    kinds, links = {}, {}
    with archive.open("rb") as src:
        for name, kind, _, size in binding.newc_members(src, archive.stat().st_size):
            if name in (b"TRAILER!!!", b".", b"./"):
                continue
            path = os.fsdecode(name.removeprefix(b"./"))
            kinds[path] = kind
            if kind == stat.S_IFLNK:
                links[path] = os.fsdecode(src.read(size))
            else:
                links.pop(path, None)
    return kinds, links


def _guest_destination(name, links):
    _need(name.startswith("/") and "\0" not in name, f"invalid ELF runtime pathname: {name}")
    parts = posixpath.normpath(name).lstrip("/").split("/")
    for _ in range(40):
        for index in range(1, len(parts) + 1):
            prefix = "/".join(parts[:index])
            if prefix in links:
                target = posixpath.join("/", *parts[:index - 1], links[prefix], *parts[index:])
                parts = posixpath.normpath(target).lstrip("/").split("/")
                break
        else:
            _need(parts[0] not in ("", "ksft", "ksledger") and parts != ["init"], f"runtime path overlaps controlled guest files: {name}")
            return Path(*parts)
    raise BuildError(f"cyclic base ramdisk symlink in runtime pathname: {name}")


def _elf(path):
    with path.open("rb") as stream:
        header = stream.read(20)
    if not header.startswith(b"\x7fELF"):
        return False
    _need(len(header) == 20 and header[5] in (1, 2), f"malformed installed ELF: {path}")
    kind, machine = struct.unpack("<HH" if header[5] == 1 else ">HH", header[16:20])
    if kind not in (2, 3):  # Relocatable objects, including BPF fixtures, are not processes.
        return False
    _need(header[4:6] == b"\x02\x01" and machine == 243, f"installed executable is not little-endian RV64 ELF: {path}")
    return True


def _runtime_libraries(installed, staging, compiler, readelf, log, links=None):
    """Resolve DT_NEEDED transitively using the cross compiler, never host ldd."""
    links = links or {}
    queue = deque(path for path in _walk(installed) if path.is_file() and not path.is_symlink() and _elf(path))
    scanned = set()
    copied = {}
    search = None

    def locate(name):
        nonlocal search
        _need(name and "/" not in name and name not in (".", ".."), f"unsupported ELF dependency name: {name!r}")
        answer = log.run([compiler, f"-print-file-name={name}"], capture=True).strip()
        candidate = Path(answer)
        if candidate.is_file() and answer != name:
            return candidate.resolve()
        if search is None:
            sysroot = log.run([compiler, "-print-sysroot"], capture=True).strip()
            multiarch = log.run([compiler, "-print-multiarch"], capture=True).strip()
            directories = log.run([compiler, "-print-search-dirs"], capture=True)
            search = []
            for line in directories.splitlines():
                if line.startswith("libraries: ="):
                    search.extend(Path(part) for part in line.removeprefix("libraries: =").split(os.pathsep) if part)
            if sysroot:
                for base in ("lib", "usr/lib", "lib64", "usr/lib64"):
                    search.append(Path(sysroot) / base)
                    if multiarch:
                        search.append(Path(sysroot) / base / multiarch)
        for directory in search:
            if (directory / name).is_file():
                return (directory / name).resolve()
        raise BuildError(f"missing RV64 runtime library {name}; install its cross/sysroot development package")

    def install(name, destination):
        relative = _guest_destination(destination, links)
        if relative in copied:
            _need(copied[relative][0] == name, f"conflicting runtime libraries at /{relative}")
            return
        source = locate(name)
        _need(_elf(source), f"runtime dependency is not an RV64 ELF library: {source}")
        target = staging / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        target.chmod(0o755)
        copied[relative] = (name, source)
        queue.append(source)

    while queue:
        path = queue.popleft().resolve()
        if path in scanned:
            continue
        scanned.add(path)
        info = log.run([readelf, "-W", "-l", "-d", path], capture=True)
        interpreter = re.search(r"Requesting program interpreter:\s*([^\]]+)\]", info)
        if interpreter:
            name = interpreter[1].strip()
            install(posixpath.basename(name), name)
        rpaths = re.findall(r"\((?:RUNPATH|RPATH)\).*?\[([^\]]*)\]", info)
        for name in re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", info):
            # Libraries installed alongside a test and addressed through its
            # $ORIGIN path already belong to the final /ksft archive.
            local = False
            if path.is_relative_to(installed):
                for group in rpaths:
                    for item in group.split(":"):
                        if "$ORIGIN" in item or "${ORIGIN}" in item:
                            directory = item.replace("${ORIGIN}", str(path.parent)).replace("$ORIGIN", str(path.parent))
                            candidate = (Path(directory) / name).resolve()
                            if candidate.is_relative_to(installed) and candidate.is_file():
                                local = True
            if not local:
                install(name, f"/lib/{name}")
    return [str(path) for path in sorted(copied)]


def _inventory(raw, installed, targets, scope):
    try:
        entries = [line.strip() for line in raw.decode("utf-8").splitlines()
                   if line.strip() and not line.lstrip().startswith("#")]
    except UnicodeError as exc:
        raise BuildError("installed selftest inventory is not UTF-8") from exc
    _need(entries and len(entries) == len(set(entries)), "installed selftest inventory is empty or contains duplicates")
    for entry in entries:
        _need(re.fullmatch(r"[^:\s]+:[^:\s]+", entry), f"invalid installed selftest entry: {entry!r}")
        collection, name = entry.split(":")
        components = (collection + "/" + name).split("/")
        _need(all(part not in ("", ".", "..") for part in components), f"unsafe installed selftest entry: {entry}")
        path = installed.joinpath(*components)
        _need(path.resolve().is_relative_to(installed) and path.is_file(), f"installed inventory names a missing or external test: {entry}")
    for target in targets:
        _need(any(entry.split(":")[0] == target or entry.startswith(target + "/") for entry in entries),
              f"no installed entries for requested target: {target}")
    _need(scope == "full" or any(scope in (entry, entry.split(":")[0]) for entry in entries),
          f"requested scope is not in installed inventory: {scope}")
    return entries


def _selftests(source, output, args, staging, log):
    command = ["make", "-C", str(source / "tools/testing/selftests"), f"O={output}",
               "ARCH=riscv", f"CROSS_COMPILE={_cross_prefix(args.cross_compile)}", "ALIGN_STATIC_PIES=",
               f"KSFT_INSTALL_PATH={staging}", "FORCE_TARGETS=1", "SKIP_TARGETS=", f"-j{args.jobs}"]
    if args.targets:
        command.append("TARGETS=" + " ".join(args.targets))
    log.run([*command, "install"])
    inventory = staging / "kselftest-list.txt"
    _need(inventory.is_file(), "selftests install did not produce kselftest-list.txt")
    raw = inventory.read_bytes()
    _inventory(raw, staging, args.targets, args.scope)
    return raw


def _provenance(path, log, output=None):
    result = {"path": str(path)}
    if output is not None:
        result["build"] = str(output)
    if path.is_dir() and shutil.which("git"):
        revision = log.run(["git", "-C", path, "rev-parse", "HEAD"], capture=True, optional=True)
        if revision:
            result["revision"] = revision.strip()
    return result


def _check_overlay(root, kinds):
    for path in _walk(root):
        name = path.relative_to(root).as_posix()
        if path.is_dir():
            _need(name not in kinds or kinds[name] == stat.S_IFDIR,
                  f"base ramdisk has a non-directory at overlay directory /{name}")


def prepare(root: Path, args) -> Path:
    """Return a sealed recipe.json; failed attempts retain build.log, not results.

    Existing source .config files select in-source incremental builds. Explicit
    output directories otherwise take precedence, then configured source/build,
    then a source-path-keyed workdir/.build cache. Configuration fragments and
    required boot/static-BusyBox settings intentionally update that configuration.
    """
    root = Path(root).expanduser().resolve()
    workdir = Path(getattr(args, "workdir", None) or root / "inputs").expanduser().resolve()
    identifier = getattr(args, "id", None)
    _need(isinstance(identifier, str) and store.ID.fullmatch(identifier), "prepare requires a valid generated or explicit run ID")
    destination = workdir / identifier
    _need(not os.path.lexists(destination), f"input ID already exists: {identifier}")
    _need(not os.path.lexists(root / "runs" / identifier), f"run ID already exists: {identifier}")
    _need(args.jobs > 0 and args.timeout > 0 and args.test_timeout >= 0 and args.smp > 0,
          "jobs, timeout and smp must be positive; test_timeout must be nonnegative")
    _need(bool(getattr(args, "busybox", None)) != bool(getattr(args, "ramdisk", None)), "provide exactly one of BusyBox source or base ramdisk")
    for target in args.targets:
        _need(re.fullmatch(r"[A-Za-z0-9_.+/-]+", target) and all(part not in ("", ".", "..") for part in target.split("/")),
              f"invalid selftest target: {target!r}")
    for name in ("kernel_build", "busybox_build", "qemu_build"):
        requested = getattr(args, name, None)
        if requested is not None:
            _need(not Path(requested).expanduser().resolve().is_relative_to(destination),
                  "build outputs must be outside the immutable input directory")
    workdir.mkdir(parents=True, exist_ok=True)
    destination.mkdir()  # Exclusive reservation happens before any build or source mutation.
    logpath = destination / "build.log"
    with logpath.open("w", encoding="utf-8") as logfile:
        log = _Log(logfile)
        try:
            log.note("Preparing local-source RV64 inputs; only build/config outputs are mutated, never cleaned or reset.")
            source = _source(args.kernel, "kernel", ("Makefile", "tools/testing/selftests/Makefile"))
            cross = _cross_prefix(args.cross_compile)
            compiler = _tool(cross + "gcc")
            _tool("make")
            readelf = shutil.which(cross + "readelf") or _tool("readelf")
            compiler_version = log.run([compiler, "--version"], capture=True).splitlines()
            _need(compiler_version, f"cross compiler reported no version: {compiler}")
            toolchain = compiler_version[0]
            output = _output(source, getattr(args, "kernel_build", None), workdir, "kernel", log)
            qemu, qemu_source, qemu_output, qemu_version = _qemu(
                args.qemu, getattr(args, "qemu_build", None), workdir, log, jobs=args.jobs,
            )
            firmware = _firmware(getattr(args, "firmware", None), qemu, qemu_source, qemu_output)
            version = _kernel(source, output, args, destination, log)
            provenance = {"kernel": _provenance(source, log, output),
                          "qemu": _provenance(qemu_source or qemu, log, qemu_output)}
            with tempfile.TemporaryDirectory(prefix=".prepare-", dir=workdir) as temporary:
                temporary = Path(temporary)
                base = temporary / "base.cpio"
                if getattr(args, "busybox", None):
                    busybox = _source(args.busybox, "BusyBox", ("Makefile",))
                    busybox_output = _output(busybox, getattr(args, "busybox_build", None), workdir, "busybox", log)
                    base_root = temporary / "base"
                    base_root.mkdir()
                    _busybox(busybox, busybox_output, args, base_root, log)
                    _pack_tree(base_root, base)
                    provenance["busybox"] = _provenance(busybox, log, busybox_output)
                else:
                    original = Path(args.ramdisk).expanduser().resolve(strict=True)
                    _base_ramdisk(original, base)
                    provenance["ramdisk"] = {"path": str(original), "sha256": binding.sha(original)}
                kinds, links = _base_layout(base)
                installed = temporary / "tests"
                installed.mkdir()
                inventory = _selftests(source, output, args, installed, log)
                control = temporary / "control"
                control.mkdir()
                _pack_tree(installed, destination / "tests.cpio", prefix="ksft", manifest=control / "ksft.sha256")
                with (destination / "tests.cpio").open("rb") as tests:
                    archived_inventory, hashes = binding.read_tests(tests)
                _need(inventory == archived_inventory, "inventory changed while packing installed selftests")
                (destination / "kselftest-list.txt").write_bytes(archived_inventory)
                libraries = temporary / "libraries"
                libraries.mkdir()
                runtime_files = _runtime_libraries(installed, libraries, compiler, readelf, log, links)
                env = {
                    "kernel": binding.sha(destination / "Image"),
                    "tests": binding.sha(destination / "tests.cpio"),
                    "config_sha256": binding.sha(destination / "config.txt"),
                    "tests_manifest_sha256": binding.sha(control / "ksft.sha256"),
                    "toolchain": toolchain, "qemu": str(qemu), "qemu_sha256": binding.sha(qemu),
                    "qemu_version": qemu_version, "firmware": str(firmware), "firmware_sha256": binding.sha(firmware),
                    "cpu": args.cpu, "smp": args.smp, "memory": args.memory,
                    "test_timeout": args.test_timeout, "timeout": args.timeout,
                    "completion_token": secrets.token_hex(24), "source": provenance,
                    "targets": list(args.targets), "runtime_libraries": runtime_files,
                }
                spec = {
                    "id": identifier, "platform": f"RV64 QEMU virt {args.smp} vCPU {args.memory}",
                    "profile": args.profile, "version": version, "scope": args.scope, "bind_guest": True,
                    "compare_to": getattr(args, "compare_to", None), "parent_run_id": getattr(args, "parent_run_id", None),
                    "ramdisk_method": "validated newc base + guest controls + RV64 runtime libraries + exact tests CPIO",
                    "notice": "Source configurations and build outputs are incrementally updated; prepared inputs are private read-only snapshots. Full suite selection does not imply guest runtime dependencies beyond the supplied base and ELF libraries are installed.",
                    "change": {"kind": "attempt", "title": getattr(args, "title", None) or identifier,
                               "what": "Build local-source RV64 kernel and selftests, then capture QEMU execution",
                               "why": getattr(args, "why", None) or "Measure the requested scope on the recorded local-source inputs"},
                    "env": env,
                    "paths": {"kernel": "Image", "config": "config.txt", "tests": "tests.cpio",
                              "ramdisk": "initrd.cpio", "inventory": "kselftest-list.txt", "build_log": "build.log"},
                }
                from .qemu_adapter import write_control
                timeout_binary = _timeout(compiler, temporary / "guest-timeout", log)
                write_control(control, spec, hashes, timeout_binary=timeout_binary)
                for overlay, archive in ((control, temporary / "control.cpio"), (libraries, temporary / "libraries.cpio")):
                    _check_overlay(overlay, kinds)
                    _pack_tree(overlay, archive)
                with (destination / "initrd.cpio").open("wb") as out:
                    for part in (base, temporary / "control.cpio", temporary / "libraries.cpio", destination / "tests.cpio"):
                        with part.open("rb") as stream:
                            shutil.copyfileobj(stream, out, BLOCK)
                with (destination / "initrd.cpio").open("rb") as ramdisk, (destination / "tests.cpio").open("rb") as tests:
                    binding.verify_initrd(ramdisk, tests)
                env["ramdisk"] = binding.sha(destination / "initrd.cpio")
                (destination / "recipe.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
            log.note(f"Prepared immutable recipe {destination / 'recipe.json'}")
        except (OSError, ValueError) as exc:
            log.note(f"PREPARATION FAILED: {exc}")
            raise BuildError(f"{exc}; build log: {logpath}") from exc
    for path in destination.iterdir():
        path.chmod(0o444)
    destination.chmod(0o555)
    return destination / "recipe.json"
