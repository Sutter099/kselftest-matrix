import gzip
import hashlib
import io
import json
import os
import struct
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ksledger import qemu_binding as binding
from ksledger import qemu_build as build


class QemuBuildTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="qemu source paths '")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.logfile = io.StringIO()
        self.log = build._Log(self.logfile)
        self.stderr = io.StringIO()
        # Keep both subprocess diagnostics and preparation notices out of the test runner.
        self.redirect = redirect_stderr(self.stderr)
        self.redirect.__enter__()
        self.addCleanup(self.redirect.__exit__, None, None, None)

    def tree(self, name):
        path = self.root / name
        path.mkdir(parents=True)
        return path

    def suite(self, name="installed tests"):
        root = self.tree(name)
        (root / "mm").mkdir()
        (root / "kselftest").mkdir()
        (root / "mm/test one.sh").write_text("#!/bin/sh\nexit 0\n")
        (root / "mm/test").write_text("#!/bin/sh\nexit 0\n")
        (root / "kselftest-list.txt").write_text("mm:test\n")
        (root / "run_kselftest.sh").write_text("#!/bin/sh\n")
        (root / "kselftest/runner.sh").write_text("#!/bin/sh\n")
        return root

    def elf(self, path, *, machine=243, kind=3):
        path.parent.mkdir(parents=True, exist_ok=True)
        data = b"\x7fELF\x02\x01\x01" + b"\0" * 9 + struct.pack("<HH", kind, machine)
        path.write_bytes(data + path.name.encode())
        return path

    def args(self, **overrides):
        args = dict(
            id="trial", kernel=self.root / "kernel", qemu=self.root / "qemu-system-riscv64",
            busybox=None, ramdisk=self.root / "base.cpio", workdir=None,
            kernel_build=None, busybox_build=None, qemu_build=None,
            cross_compile="riscv64-linux-gnu-", jobs=2, targets=["mm"], scope="full",
            timeout=120, test_timeout=45, cpu="rv64", smp=2, memory="512M",
            firmware=self.root / "firmware.bin", config=None, fragment=[],
            compare_to=None, parent_run_id=None, profile="rv64-qemu", title=None, why=None,
        )
        args.update(overrides)
        return SimpleNamespace(**args)

    def test_subprocess_failure_preserves_diagnostics_without_stdout(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout), self.assertRaisesRegex(build.BuildError, "exit 9"):
            self.log.run([sys.executable, "-c", "import sys; print('partial build'); print('missing header', file=sys.stderr); sys.exit(9)"])
        self.assertIn("partial build", self.logfile.getvalue())
        self.assertIn("missing header", self.logfile.getvalue())
        self.assertIn("missing header", self.stderr.getvalue())
        self.assertEqual(stdout.getvalue(), "")

    def test_configured_source_and_explicit_output_are_not_cleaned(self):
        source = self.tree("kernel source")
        config = source / ".config"
        config.write_text("CONFIG_KEEP=y\n")
        self.assertEqual(build._output(source, None, self.root, "kernel", self.log), source)
        self.assertEqual(config.read_text(), "CONFIG_KEEP=y\n")
        for kind in ("kernel", "busybox"):
            with self.subTest(kind=kind), self.assertRaisesRegex(build.BuildError, "will not be cleaned"):
                build._output(source, self.root / "other output", self.root, kind, self.log)
            self.assertEqual(config.read_text(), "CONFIG_KEEP=y\n")
            self.assertFalse((self.root / "other output").exists())

    def test_separate_configured_output_is_reused_without_source_copy(self):
        source = self.tree("busybox source")
        configured = source / "build"
        configured.mkdir()
        (configured / ".config").write_text("CONFIG_STATIC=y\n")
        self.assertEqual(build._output(source, None, self.root, "busybox", self.log), configured)
        explicit = self.tree("explicit output")
        self.assertEqual(build._output(source, explicit, self.root, "busybox", self.log), explicit)

    def test_configuration_changes_preserve_unrelated_settings(self):
        config = self.root / ".config"
        config.write_text('# Original configuration\nCONFIG_BPF=n\nCONFIG_OTHER="a value"\n# CONFIG_IKCONFIG is not set\n')
        build._set_config(config, {"IKCONFIG": "y", "INITRAMFS_SOURCE": '""'})
        self.assertEqual(config.read_text(), '# Original configuration\nCONFIG_BPF=n\nCONFIG_OTHER="a value"\nCONFIG_IKCONFIG=y\nCONFIG_INITRAMFS_SOURCE=""\n')
        with self.assertRaisesRegex(build.BuildError, "CONFIG_IKCONFIG_PROC=y"):
            build._require_config(config, {"IKCONFIG_PROC": "y"})

    def test_unchanged_configuration_keeps_timestamp_for_incremental_build(self):
        config = self.root / ".config"
        config.write_text("CONFIG_IKCONFIG=y\n")
        os.utime(config, ns=(1234567890000000000, 1234567890000000000))
        before = config.stat().st_mtime_ns
        build._set_config(config, {"IKCONFIG": "y"})
        self.assertEqual(config.stat().st_mtime_ns, before)

    def test_initial_config_cannot_overwrite_configured_tree(self):
        source = self.tree("kernel")
        (source / ".config").write_text("CONFIG_USER_VALUE=y\n")
        initial = self.root / "initial config"
        initial.write_text("CONFIG_USER_VALUE=n\n")
        with self.assertRaisesRegex(build.BuildError, "already configured"):
            build._kernel(source, source, self.args(config=initial), self.root, self.log)
        self.assertEqual((source / ".config").read_text(), "CONFIG_USER_VALUE=y\n")

    def test_archive_paths_and_manifest_bind_actual_file_bytes(self):
        root = self.suite()
        (root / "mm/alias").symlink_to("test one.sh")
        archive = self.root / "suite archive.cpio"
        manifest = self.root / "full manifest"
        build._pack_tree(root, archive, prefix="ksft", manifest=manifest)
        with archive.open("rb") as src:
            inventory, hashes = binding.read_tests(src)
        self.assertEqual(inventory, b"mm:test\n")
        self.assertEqual(hashes["kselftest-list.txt"], hashlib.sha256(inventory).hexdigest())
        records = dict(line.split("  ", 1)[::-1] for line in manifest.read_text().splitlines())
        self.assertEqual(records["mm/test one.sh"], binding.sha(root / "mm/test one.sh"))
        self.assertNotIn("mm/alias", records)
        self.assertIn("kselftest/runner.sh", records)

    def test_archive_identity_ignores_host_timestamps_but_binds_symlinks(self):
        root = self.suite()
        alias = root / "mm/alias"
        alias.symlink_to("test")
        first, second = self.root / "first.cpio", self.root / "second.cpio"
        build._pack_tree(root, first, prefix="ksft")
        for path in root.rglob("*"):
            os.utime(path, (1234567890, 1234567890), follow_symlinks=False)
        build._pack_tree(root, second, prefix="ksft")
        self.assertEqual(binding.sha(first), binding.sha(second))
        alias.unlink()
        alias.symlink_to("test one.sh")
        build._pack_tree(root, second, prefix="ksft")
        self.assertNotEqual(binding.sha(first), binding.sha(second))

    def test_manifest_rejects_ambiguous_newline_filename(self):
        root = self.suite()
        (root / "mm/hidden\nentry").write_text("content")
        with self.assertRaisesRegex(build.BuildError, "checksum manifest filename"):
            build._pack_tree(root, self.root / "tests.cpio", prefix="ksft", manifest=self.root / "manifest")

    def test_base_ramdisk_accepts_gzip_without_extracting_symlinks(self):
        root = self.tree("base")
        (root / "bin").mkdir()
        (root / "bin/sh").symlink_to("busybox")
        archive = self.root / "base.cpio"
        build._pack_tree(root, archive)
        compressed = self.root / "base.gz"
        compressed.write_bytes(gzip.compress(archive.read_bytes(), mtime=0))
        normalized = self.root / "normalized.cpio"
        build._base_ramdisk(compressed, normalized)
        self.assertEqual(normalized.read_bytes(), archive.read_bytes())
        self.assertEqual(build._base_layout(normalized)[1], {"bin/sh": "busybox"})
        self.assertFalse((self.root / "bin").exists())

    def test_base_ramdisk_rejects_unknown_truncated_and_suite_payloads(self):
        for index, data in enumerate((b"BZh-not-newc", b"\x1f\x8bbroken", b"070701")):
            with self.subTest(data=data):
                archive = self.root / f"bad-{index}"
                archive.write_bytes(data)
                with self.assertRaises((build.BuildError, binding.BindingError)):
                    build._base_ramdisk(archive, self.root / "normalized")
        suite = self.suite()
        archive = self.root / "tests.cpio"
        build._pack_tree(suite, archive, prefix="ksft")
        with self.assertRaisesRegex(binding.BindingError, "prefix writes /ksft"):
            build._base_ramdisk(archive, self.root / "normalized")

    def test_runtime_destinations_resolve_merged_usr_without_traversing_alias(self):
        links = {"lib": "usr/lib", "lib64": "/lib"}
        self.assertEqual(build._guest_destination("/lib64/loader", links), Path("usr/lib/loader"))
        with self.assertRaisesRegex(build.BuildError, "controlled guest files"):
            build._guest_destination("/lib/libc.so", {"lib": "/ksft"})
        with self.assertRaisesRegex(build.BuildError, "cyclic"):
            build._guest_destination("/lib/libc.so", {"lib": "/lib"})

    def test_partial_inventory_cannot_publish_selected_target(self):
        installed = self.suite()
        with self.assertRaisesRegex(build.BuildError, "requested target: timers"):
            build._inventory(b"mm:test\n", installed, ["mm", "timers"], "full")
        with self.assertRaisesRegex(build.BuildError, "missing or external test"):
            build._inventory(b"mm:missing\n", installed, ["mm"], "full")
        with self.assertRaisesRegex(build.BuildError, "duplicates"):
            build._inventory(b"mm:test\nmm:test\n", installed, [], "full")
        with self.assertRaisesRegex(build.BuildError, "requested scope"):
            build._inventory(b"mm:test\n", installed, [], "mm:other")

    def test_nested_collection_satisfies_explicit_parent_target(self):
        installed = self.tree("nested tests")
        test = installed / "riscv/hwprobe/test"
        test.parent.mkdir(parents=True)
        test.write_text("test")
        self.assertEqual(build._inventory(b"riscv/hwprobe:test\n", installed, ["riscv"], "full"), ["riscv/hwprobe:test"])

    def test_runtime_library_closure_copies_only_needed_rv64_objects(self):
        installed = self.tree("elf tests")
        program = self.elf(installed / "mm/test", kind=2)
        self.elf(installed / "mm/bpf.o", machine=247, kind=1)
        libraries = self.tree("cross sysroot")
        for name in ("ld-linux-riscv64-lp64d.so.1", "libone.so", "libtwo.so", "libunused.so"):
            self.elf(libraries / name)
        staging = self.tree("runtime overlay")
        descriptions = {
            str(program): "[Requesting program interpreter: /lib/ld-linux-riscv64-lp64d.so.1]\n(NEEDED) Shared library: [libone.so]\n",
            str(libraries / "libone.so"): "(NEEDED) Shared library: [libtwo.so]\n",
            str(libraries / "libtwo.so"): "(NEEDED) Shared library: [libone.so]\n",
        }

        def query(argv, **kwargs):
            if argv[0] == "readelf":
                return descriptions.get(str(argv[-1]), "")
            name = argv[1].removeprefix("-print-file-name=")
            return str(libraries / name) + "\n"

        with patch.object(self.log, "run", side_effect=query):
            copied = build._runtime_libraries(installed, staging, "gcc", "readelf", self.log)
        self.assertEqual(set(copied), {"lib/ld-linux-riscv64-lp64d.so.1", "lib/libone.so", "lib/libtwo.so"})
        self.assertEqual((staging / "lib/libtwo.so").read_bytes(), (libraries / "libtwo.so").read_bytes())
        self.assertFalse((staging / "lib/libunused.so").exists())

    def test_runtime_libraries_report_missing_cross_dependency(self):
        installed = self.tree("elf tests")
        self.elf(installed / "test")
        staging = self.tree("runtime overlay")

        def query(argv, **kwargs):
            if argv[0] == "readelf":
                return "(NEEDED) Shared library: [libmissing.so]\n"
            if argv[1].startswith("-print-file-name="):
                return "libmissing.so\n"
            return ""

        with patch.object(self.log, "run", side_effect=query), self.assertRaisesRegex(build.BuildError, "missing RV64 runtime library libmissing.so"):
            build._runtime_libraries(installed, staging, "gcc", "readelf", self.log)
        self.assertEqual(list(staging.iterdir()), [])

    def test_host_executables_are_rejected_but_bpf_fixtures_are_not(self):
        wrong = self.elf(self.root / "host-test", machine=62, kind=2)
        with self.assertRaisesRegex(build.BuildError, "not little-endian RV64"):
            build._elf(wrong)
        self.assertFalse(build._elf(self.elf(self.root / "bpf.o", machine=247, kind=1)))

    def test_binary_qemu_skips_build_and_pins_explicit_firmware(self):
        executable = self.root / "qemu executable"
        executable.write_text("executable")
        executable.chmod(0o755)
        with patch.object(self.log, "run", return_value="QEMU emulator version test\n"):
            path, source, output, version = build._qemu(executable, None, self.root, self.log)
        self.assertEqual(path, executable)
        self.assertIsNone(source)
        self.assertIsNone(output)
        self.assertEqual(version, "QEMU emulator version test")
        self.assertFalse((self.root / ".build").exists())
        firmware = self.root / "firmware with spaces.bin"
        firmware.write_bytes(b"RV64 firmware")
        self.assertEqual(build._firmware(firmware, executable), firmware)
        with self.assertRaisesRegex(build.BuildError, "not an executable"):
            build._qemu(executable, self.root / "output", self.root, self.log)

    def test_qemu_build_failure_never_uses_stale_binary(self):
        source = self.tree("qemu source")
        (source / "configure").write_text("configure")
        output = source / "build"
        output.mkdir()
        (output / "build.ninja").write_text("build")
        (output / "qemu-system-riscv64").write_text("stale binary")
        with patch.object(build, "_tool", return_value="ninja"), patch.object(self.log, "run", side_effect=build.BuildError("ninja failed")):
            with self.assertRaisesRegex(build.BuildError, "ninja failed"):
                build._qemu(source, None, self.root, self.log)
        self.assertEqual((output / "qemu-system-riscv64").read_text(), "stale binary")

    def test_build_output_cannot_pollute_immutable_input_directory(self):
        with self.assertRaisesRegex(build.BuildError, "outside the immutable input"):
            build.prepare(self.root, self.args(kernel_build=self.root / "inputs/trial/kernel"))
        self.assertFalse((self.root / "inputs/trial").exists())

    def test_relative_cross_prefix_is_resolved_before_changing_build_directory(self):
        prefix = "toolchains with spaces/riscv64-linux-gnu-"
        self.assertEqual(build._cross_prefix(prefix), str(Path(prefix).resolve()))
        self.assertEqual(build._cross_prefix("riscv64-linux-gnu-"), "riscv64-linux-gnu-")

    def test_duplicate_id_rejected_before_reading_missing_sources(self):
        directory = self.root / "inputs/trial"
        directory.mkdir(parents=True)
        (directory / "recipe.json").write_text("existing immutable attempt")
        with self.assertRaisesRegex(build.BuildError, "input ID already exists"):
            build.prepare(self.root, self.args())
        self.assertEqual((directory / "recipe.json").read_text(), "existing immutable attempt")
        self.assertFalse((directory / "build.log").exists())

    def test_failed_preparation_retains_log_without_recipe(self):
        with self.assertRaisesRegex(build.BuildError, "build log:"):
            build.prepare(self.root, self.args())
        directory = self.root / "inputs/trial"
        self.assertIn("PREPARATION FAILED", (directory / "build.log").read_text())
        self.assertFalse((directory / "recipe.json").exists())
        self.assertFalse((self.root / "runs").exists())

    def test_full_snapshot_binds_manifest_archive_and_private_kernel(self):
        source = self.tree("kernel")
        (source / "Makefile").write_text("kernel")
        (source / "tools/testing/selftests").mkdir(parents=True)
        (source / "tools/testing/selftests/Makefile").write_text("selftests")
        (source / ".config").write_text("CONFIG_USER_SETTING=y\n")
        base_root = self.tree("base")
        (base_root / "bin").mkdir()
        (base_root / "bin/sh").symlink_to("busybox")
        build._pack_tree(base_root, self.root / "base.cpio")
        executable = self.root / "qemu-system-riscv64"
        executable.write_text("QEMU")
        executable.chmod(0o755)
        firmware = self.root / "firmware.bin"
        firmware.write_bytes(b"OpenSBI")
        installed = self.suite()
        config = b'CONFIG_INITRAMFS_SOURCE=""\nCONFIG_IKCONFIG=y\n'
        image = b"ImageIKCFG_ST" + gzip.compress(config, mtime=0) + b"IKCFG_ED"

        def kernel(source, output, args, destination, log):
            (destination / "Image").write_bytes(image)
            (destination / "config.txt").write_bytes(config)
            return "test-version"

        def selftests(source, output, args, destination, log):
            import shutil
            shutil.copytree(installed, destination, dirs_exist_ok=True)
            return b"mm:test\n"
        def timeout_helper(compiler, destination, log):
            return self.elf(destination, kind=2)


        with patch.object(build, "_tool", return_value="gcc"), patch.object(build._Log, "run", return_value="test compiler\n"), \
             patch.object(build, "_qemu", return_value=(executable, None, None, "test QEMU")), \
             patch.object(build, "_kernel", side_effect=kernel), patch.object(build, "_selftests", side_effect=selftests), \
             patch.object(build, "_provenance", side_effect=lambda path, log, output=None: {"path": str(path)}), \
             patch.object(build, "_timeout", side_effect=timeout_helper):
            recipe = build.prepare(self.root, self.args())
        # Restore write permission for tempfile cleanup, not for the preparation API.
        self.addCleanup(recipe.parent.chmod, 0o755)
        spec = json.loads(recipe.read_text())
        self.assertEqual(recipe.stat().st_mode & 0o222, 0)
        self.assertEqual(recipe.parent.stat().st_mode & 0o222, 0)
        self.assertTrue(spec["bind_guest"])
        self.assertEqual(spec["env"]["qemu"], str(executable))
        self.assertEqual(spec["env"]["firmware_sha256"], binding.sha(firmware))
        for key in ("kernel", "tests", "ramdisk"):
            self.assertEqual(spec["env"][key], binding.sha(recipe.parent / spec["paths"][key]))
        for value in spec["paths"].values():
            self.assertFalse(Path(value).is_absolute())
            self.assertTrue((recipe.parent / value).is_file())
        with (recipe.parent / "initrd.cpio").open("rb") as initrd, (recipe.parent / "tests.cpio").open("rb") as tests:
            binding.verify_initrd(initrd, tests)
        (source / ".config").write_text("changed after preparation\n")
        self.assertEqual((recipe.parent / "config.txt").read_bytes(), config)
        self.assertEqual((recipe.parent / "Image").read_bytes(), image)
        self.assertFalse(list((self.root / "inputs").glob(".prepare-*")))
