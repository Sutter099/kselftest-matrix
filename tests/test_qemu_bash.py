"""BusyBox preparation must not manufacture a different shell as Bash."""

import io
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ksledger import qemu_build


class BashPreservationTest(unittest.TestCase):
    def test_busybox_install_does_not_create_a_fake_bash(self):
        self.check_bash(False)

    @unittest.skipUnless(shutil.which("bash"), "real Bash is required for symlink coverage")
    def test_busybox_install_preserves_a_working_bash_symlink(self):
        self.check_bash(True)

    def check_bash(self, present):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            source.mkdir()
            (source / ".config").write_text("".join(
                f"CONFIG_{name}={value}\n" for name, value in qemu_build.BUSYBOX_CONFIG.items()
            ))
            staging = root / "guest"
            (staging / "bin").mkdir(parents=True)
            bash = staging / "bin/bash"
            if present:
                bash.symlink_to(shutil.which("bash"))
                target = os.readlink(bash)

            def install(argv, **kwargs):
                if argv[-1] == "install":
                    (staging / "bin/busybox").write_bytes(b"installed BusyBox fixture")
                return ""

            args = SimpleNamespace(cross_compile="riscv64-linux-gnu-", jobs=1)
            log = qemu_build._Log(io.StringIO())
            with patch.object(log, "run", side_effect=install), redirect_stderr(io.StringIO()):
                qemu_build._busybox(source, source, args, staging, log)
            if not present:
                self.assertFalse(os.path.lexists(bash))
            else:
                self.assertTrue(bash.is_symlink())
                self.assertEqual(os.readlink(bash), target)
                result = subprocess.run(
                    [str(bash), "-c", 'values=(real bash); printf "%s" "${values[1]}"'],
                    capture_output=True, timeout=3,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, b"bash")
