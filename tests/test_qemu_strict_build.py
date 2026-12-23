"""Exercise target selection/failure semantics with a tiny real make fixture."""

import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace

from ksledger import qemu_build


MAKEFILE = """TARGETS ?= good bpf broken
.PHONY: install
install:
\t@mkdir -p "$(KSFT_INSTALL_PATH)"
\t@: > "$(KSFT_INSTALL_PATH)/kselftest-list.txt"
\t@for target in $(filter-out $(SKIP_TARGETS),$(TARGETS)); do \\
\t  if [ "$$target" = broken ] && [ -f fail-target ]; then \\
\t    echo 'fixture collection failed to compile' >&2; \\
\t    if [ -n "$(FORCE_TARGETS)" ]; then exit 23; fi; \\
\t  else \\
\t    mkdir -p "$(KSFT_INSTALL_PATH)/$$target"; \\
\t    printf 'test fixture\\n' > "$(KSFT_INSTALL_PATH)/$$target/check"; \\
\t    printf '%s:check\\n' "$$target" >> "$(KSFT_INSTALL_PATH)/kselftest-list.txt"; \\
\t  fi; \\
\tdone
"""


@unittest.skipUnless(shutil.which("make"), "make is required for build contract coverage")
class StrictSelftestBuildTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source"
        self.suite = self.source / "tools/testing/selftests"
        self.suite.mkdir(parents=True)
        (self.suite / "Makefile").write_text(MAKEFILE)
        self.staging = self.root / "installed"
        self.output = self.root / "output"
        self.output.mkdir()
        self.args = SimpleNamespace(cross_compile="riscv64-linux-gnu-", jobs=1,
                                    targets=[], scope="full")
        self.logfile = io.StringIO()
        self.log = qemu_build._Log(self.logfile)

    def build(self):
        with redirect_stderr(io.StringIO()):
            return qemu_build._selftests(self.source, self.output, self.args, self.staging, self.log)

    def test_default_build_includes_bpf(self):
        raw = self.build()
        self.assertEqual(set(raw.decode().splitlines()), {"good:check", "bpf:check", "broken:check"})
        self.assertTrue((self.staging / "bpf/check").is_file())

    def test_default_build_rejects_partial_success(self):
        (self.suite / "fail-target").touch()
        with self.assertRaisesRegex(qemu_build.BuildError, "exit 2"):
            self.build()
        self.assertIn("fixture collection failed to compile", self.logfile.getvalue())
        self.assertTrue((self.staging / "good/check").is_file())
        self.assertFalse((self.staging / "broken/check").exists())

    def test_explicit_targets_still_fail_strictly(self):
        self.args.targets = ["good", "broken"]
        (self.suite / "fail-target").touch()
        with self.assertRaises(qemu_build.BuildError):
            self.build()

    def test_explicit_subset_only_installs_selected_targets(self):
        self.args.targets = ["good"]
        self.assertEqual(self.build(), b"good:check\n")
        self.assertFalse((self.staging / "bpf").exists())
