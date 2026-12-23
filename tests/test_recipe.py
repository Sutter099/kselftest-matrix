import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

from ksledger import store

TAP = b"boot\xff\r\n1..1\r\nok 1 selftests: mm: a\r\n# KSELFTEST-DONE\r\n"


class RecipeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.root = self.d / "ledger"
        self.path = self.d / "my recipe.json"
        self.folder = self.root / "runs/A"
        self.spec: dict = {
            "id": "A",
            "platform": "rv64",
            "version": "v1",
            "profile": "default",
            "scope": "mm:a",
            "change": {
                "kind": "baseline",
                "title": "Stock",
                "what": "A",
                "why": "measure",
            },
            "env": {
                "kernel": "rev",
                "ramdisk": "rd",
                "tests": "suite",
                "toolchain": "gcc",
            },
            "paths": {
                "kernel": "Image",
                "ramdisk": "initrd",
                "tests": "tests.sha256",
                "config": ".config",
                "inventory": "list",
                "expected_inventory": "plan",
            },
        }
        for key in ("kernel", "ramdisk", "tests"):
            (self.d / self.spec["paths"][key]).write_text(key)
        (self.d / ".config").write_text("CONFIG_A=m\n")
        for name in ("list", "plan"):
            (self.d / name).write_bytes(b"# suite\nmm:a\nmm:b\nnet/ipv6:c\n")

    def launch(self, code="", timeout=5):
        from ksledger import recipe

        self.path.write_text(json.dumps(self.spec, indent=1) + "\n")
        script = (
            "import os, sys, pathlib\n"
            "p = pathlib.Path(os.environ['KSLEDGER_RECIPE'])\n"
            "d = p.parent\n"
            "with (d/'calls').open('a') as f: print(sys.argv[1:], file=f)\n"
            f"tap = {TAP!r}\n" + (code or "sys.stdout.buffer.write(tap)")
        )
        return recipe.run(self.root, self.path, [sys.executable, "-c", script], timeout)

    def test_recipe_cli_publishes_same_site_without_a_full_baseline(self):
        from ksledger.__main__ import main
        from ksledger.report import key

        for rid, scope, tap in (
            ("A", "mm:a", TAP),
            ("B", "mm:b", b"1..1\n# selftests: mm: b\n# 1..2\n# ok 1 first\n# ok 2 second\nok 1 selftests: mm: b\n# KSELFTEST-DONE\n"),
        ):
            self.spec.update(id=rid, scope=scope, compare_to="A" if rid == "B" else None)
            self.path.write_text(json.dumps(self.spec))
            result, rc = main([
                "--root", str(self.root), "recipe", str(self.path), "--timeout", "5", "--",
                sys.executable, "-c", f"import sys; sys.stdout.buffer.write({tap!r})",
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(result["complete"])
            self.assertTrue((self.root / "site/index.html").is_file())
        site = self.root / "site"
        overview = store.read(site / "overview.json")
        self.assertIsNone(overview["fixed_baseline"])
        self.assertIsNone(overview["latest_complete_full"])
        self.assertEqual(overview["collection_run"], "B")
        self.assertEqual(overview["collections"]["mm"]["ids"], ["mm:b"])
        self.assertEqual(overview["runs"]["A"]["denominator"], 1)
        self.assertEqual(overview["runs"]["B"]["denominator"], 1)
        self.assertEqual(store.read(site / "ledger.json")["current"], "B")
        for name in ("README.md", "entries.csv", "subtests.csv", "runs.html", "run-B.html",
                     f"case-{key('mm:b/first')}.html"):
            self.assertTrue((site / name).is_file(), name)
        sealed = {p: store.digest(p) for p in (self.root / "runs").rglob("*") if p.is_file()}
        snapshot = {p.relative_to(site): store.digest(p) for p in site.rglob("*") if p.is_file()}
        published, rc = main(["--root", str(self.root), "report"])
        self.assertEqual(rc, 0)
        self.assertEqual(published["site"], str(site))
        self.assertEqual({p.relative_to(site): store.digest(p) for p in site.rglob("*") if p.is_file()}, snapshot)
        verified, rc = main(["--root", str(self.root), "verify"])
        self.assertEqual((rc, verified["runs"], verified["current"]), (0, 2, "B"))
        self.assertEqual({p: store.digest(p) for p in sealed}, sealed)
        self.assertFalse((self.root / "history").exists())
        self.spec.update(id="C", scope="mm:a", compare_to="A")
        self.path.write_text(json.dumps(self.spec))
        failed, rc = main([
            "--root", str(self.root), "recipe", str(self.path), "--timeout", "5", "--",
            sys.executable, "-c", "print('1..1\\n# selftests: mm: a\\n# KSELFTEST-DONE')",
        ])
        self.assertEqual(rc, 2)
        self.assertFalse(failed["complete"])
        incomplete = store.read(site / "overview.json")
        self.assertEqual(incomplete["collection_run"], "C")
        self.assertIsNone(incomplete["runs"]["C"]["pass_rate"])
        self.assertTrue((site / "run-C.html").exists())
        self.assertEqual(main(["--root", str(self.root), "verify"])[1], 0)

    def test_targeted_run_archives_inputs_and_only_stdout_once(self):
        self.spec["paths"].update(patch="x.patch", fragment="x.conf", build_log="build")
        (self.d / "x.patch").write_text("diff\n")
        (self.d / "x.conf").write_text("CONFIG_A=y\n")
        r = self.launch(
            "(d/'build').write_text('log'); print('host', file=sys.stderr); "
            "sys.stdout.buffer.write(tap)"
        )
        self.assertTrue(r["complete"], r["issues"])
        self.assertEqual(r["execution_status"], "completed")
        self.assertEqual(r["env"]["kernel"], "rev")
        self.assertEqual(r["paths"]["kernel"], "Image")
        self.assertEqual(r["observed"]["kernel"], store.digest(self.d / "Image"))
        self.assertEqual(r["planned"], ["mm:a"])
        self.assertEqual(r["installed"], ["mm:a", "mm:b", "net/ipv6:c"])
        self.assertEqual(gzip.decompress((self.folder / "serial.txt.gz").read_bytes()), TAP)
        for dest, src in [
            ("recipe.json", self.path),
            ("config.txt", self.d / ".config"),
            ("candidate.patch", self.d / "x.patch"),
            ("fragment.txt", self.d / "x.conf"),
            ("build.log", self.d / "build"),
            ("kselftest-list.txt", self.d / "list"),
        ]:
            self.assertEqual((self.folder / dest).read_bytes(), src.read_bytes())
        self.assertEqual((self.folder / "runner.stderr.txt").read_text(), "host\n")
        sealed = store.read(self.folder / "seal.json")["files"]
        self.assertEqual(set(sealed), set(store.FILES) | set(r["extras"]))
        self.assertEqual(store.load(self.root)["runs"][0]["execution_status"], "completed")
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.launch()
        self.assertEqual((self.d / "calls").read_text(), "['-t', 'mm:a']\n")
        (self.folder / "candidate.patch").write_text("changed")
        with self.assertRaisesRegex(ValueError, "candidate.patch"):
            store.load(self.root)

    def test_failed_build_then_retest_does_not_invent_config_or_installed_list(self):
        (self.d / ".config").unlink()
        (self.d / "list").unlink()
        (self.d / "Image").unlink()
        self.spec.update(
            scope="mm",
            compare_to=None,
            parent_run_id=None,
            requires={"CONFIG_A": "y"},
            config_reasons={"CONFIG_A": "feature"},
        )
        self.spec["change"].update(kind="config", targets=["mm:a"], explanation={"mm:a": "feature"})
        r = self.launch("raise SystemExit(10)")
        self.assertEqual((r["execution_status"], r["complete"]), ("build_failed", False))
        self.assertEqual(r["inventory_source"], "expected")
        self.assertEqual(r["planned"], ["mm:a", "mm:b"])
        self.assertIsNone(r["observed"]["kernel"])
        self.assertIn("config unavailable", r["issues"])
        self.assertIn("build_failed", r["issues"])
        self.assertEqual((self.folder / "config.txt").read_bytes(), b"")
        self.assertIsNone(r["actual_config_sha256"])
        self.assertNotIn("kselftest-list.txt", r["extras"])
        self.assertIn("expected-list.txt", r["extras"])
        self.assertEqual((self.d / "calls").read_text(), "['-c', 'mm']\n")
        self.assertIsNone(store.load(self.root)["current"])
        self.spec.update(id="B", scope="mm:a", parent_run_id="A")
        self.spec["change"]["kind"] = "retest"
        b = self.launch(
            "(d/'.config').write_text('CONFIG_A=y'); (d/'Image').write_text('new'); "
            "(d/'list').write_bytes((d/'plan').read_bytes()); sys.stdout.buffer.write(tap)"
        )
        self.assertTrue(b["complete"], b["issues"])
        self.assertEqual(b["inventory_source"], "installed")
        self.assertIsNone(b["base"])
        self.spec.update(id="C", compare_to="A", parent_run_id="B")
        self.spec["change"]["kind"] = "reverted"
        self.launch()
        row = store.load(self.root)["runs"][-1]
        self.assertEqual((row["base"], row["parent_run_id"]), ("A", "B"))
        self.assertEqual(row["config_diff"], [])
        self.assertEqual(
            store.config_diff(store.symbols(self.folder / "config.txt"), {"CONFIG_A": "y"}),
            [],
        )

    def test_adapter_failures_cannot_promote_complete_tap(self):
        for rid, code, status in [
            ("boot", "raise SystemExit(11)", "boot_failed"),
            ("host", "raise SystemExit(1)", "runner_failed"),
            ("slow", "import time; time.sleep(5)", "timeout"),
        ]:
            self.spec["id"] = rid
            r = self.launch("sys.stdout.buffer.write(tap); sys.stdout.flush(); " + code, timeout=1)
            self.assertEqual(r["execution_status"], status)
            self.assertFalse(r["complete"])
            self.assertIn(status, r["issues"])
            serial = self.root / "runs" / rid / "serial.txt.gz"
            self.assertEqual(gzip.decompress(serial.read_bytes()), TAP)
        self.assertFalse(any(r["complete"] for r in store.load(self.root)["runs"]))

    def test_fresh_serial_file_and_full_scope(self):
        self.spec.update(scope="full")
        self.spec["paths"]["serial"] = "raw.log"
        self.spec["paths"].pop("expected_inventory")
        (self.d / "list").write_text("mm:a\n")
        r = self.launch("(d/'raw.log').write_bytes(tap); print('not TAP')")
        self.assertTrue(r["complete"], r["issues"])
        self.assertEqual((self.d / "calls").read_text(), "[]\n")
        self.assertEqual((self.folder / "runner.stdout.txt").read_text(), "not TAP\n")
        self.assertEqual(gzip.decompress((self.folder / "serial.txt.gz").read_bytes()), TAP)
        self.spec["id"] = "second"
        with self.assertRaisesRegex(ValueError, "serial"):
            self.launch()
        (self.d / "raw.log").unlink()
        second = self.launch()
        self.assertFalse(second["complete"])
        self.assertEqual(second["execution_status"], "incomplete")
        self.assertEqual(store.load(self.root)["current"], "A")

    def test_detailed_replay_validates_legacy_directive_review(self):
        tap = (
            "1..1\n# selftests: mm: a\n# 1..1\n# ok 1 # SKIP unavailable\n"
            "ok 1 mm:a\n# KSELFTEST-DONE"
        )
        self.launch(f"print({tap!r})")
        store.annotate(
            self.root,
            {
                "id": "skip",
                "run": "A",
                "entry": "mm:a",
                "sub": "unavailable",
                "lines": [4],
                "author": "tester",
                "reason": "missing feature",
                "confidence": "observed",
            },
        )
        run = store.load(self.root, detailed=True)["runs"][0]
        self.assertEqual(run["reviews"][0]["sub"], "unavailable")
        self.assertEqual(run["entries"]["mm:a"]["subs"][0]["path"], [])

        path = self.root / "reviews/skip.json"
        note = store.read(path)["review"]
        note["lines"] = [5]
        store.save(path, {"review": note, "sha256": store.review_digest(note)})
        with self.assertRaisesRegex(ValueError, "cite the unique subtest verdict"):
            store.load(self.root, detailed=True)

    def test_require_plan_and_valid_recipe_before_dispatch(self):
        for bad in (
            {"scope": "mm:unknown"},
            {"notice": True},
            {"parent_run_id": "missing"},
            {"compare_to": "missing"},
            {"base": "B"},
            {"execution_status": "completed"},
            {"preflight_blocked": True},
            {"paths": {"inventory": "list"}},
            {"planned": ["mm:a"]},
        ):
            with self.subTest(bad=bad):
                old = self.spec
                self.spec = dict(old, **bad)
                with self.assertRaises(ValueError):
                    self.launch()
                self.spec = old
        (self.d / "list").unlink()
        del self.spec["paths"]["expected_inventory"]
        with self.assertRaisesRegex(ValueError, "expected_inventory"):
            self.launch()
        self.assertFalse((self.d / "calls").exists())

    def test_early_outputs_are_not_substituted_for_evidence(self):
        (self.d / "list").unlink()
        r = self.launch("(d/'list').write_text('mm:a\\n'); sys.stdout.buffer.write(tap)")
        self.assertEqual(r["execution_status"], "incomplete")
        self.assertIn("inventory differs from plan source", r["issues"])
        self.assertIn("expected-list.txt", r["extras"])
        self.assertEqual((self.folder / "kselftest-list.txt").read_text(), "mm:a\n")
        self.spec["id"] = "bad-config"
        r = self.launch("(d/'.config').write_text('partial'); raise SystemExit(10)")
        self.assertEqual(r["execution_status"], "build_failed")
        self.assertIn("invalid-config.txt", r["extras"])
        self.assertIn("config unavailable", r["issues"])
        self.spec["id"] = "no-config"
        (self.d / ".config").unlink()
        r = self.launch()
        self.assertEqual(r["execution_status"], "incomplete")
        self.assertIn("config unavailable", r["issues"])
        self.assertFalse(any(r["complete"] for r in store.load(self.root)["runs"]))

    def test_replay_rejects_unsafe_extra_names_and_unsealed_files(self):
        self.launch()
        manifest = store.read(self.folder / "manifest.json")
        seal = store.read(self.folder / "seal.json")
        for unsafe in [
            "../file",
            "serial.txt",
            "seal.json",
            "config.txt",
            "index.html",
            "recipe.json",
        ]:
            with self.subTest(name=unsafe):
                store.save(
                    self.folder / "manifest.json",
                    dict(manifest, extras=manifest["extras"] + [unsafe]),
                )
                seal["files"]["manifest.json"] = store.digest(self.folder / "manifest.json")
                store.save(self.folder / "seal.json", seal)
                with self.assertRaisesRegex(ValueError, "invalid extras"):
                    store.load(self.root)
        store.save(self.folder / "manifest.json", manifest)
        seal["files"]["manifest.json"] = store.digest(self.folder / "manifest.json")
        del seal["files"]["recipe.json"]
        store.save(self.folder / "seal.json", seal)
        with self.assertRaisesRegex(ValueError, "sealed files"):
            store.load(self.root)

    def test_config_fragment_not_final_and_artifact_evidence_is_explicit(self):
        self.spec["paths"]["fragment"] = ".config"
        with self.assertRaisesRegex(ValueError, "fragment"):
            self.launch()
        del self.spec["paths"]["fragment"]
        (self.d / "Image").unlink()
        r = self.launch()
        self.assertFalse(r["complete"])
        self.assertIn("kernel unavailable", r["issues"])
        self.assertTrue(r["config_available"])
        self.assertEqual(r["inventory_sha256"], store.digest(self.d / "list"))
        self.assertEqual((self.d / "calls").read_text(), "['-t', 'mm:a']\n")

    def test_intent_optional(self):
        self.spec.pop("change")
        self.spec["ramdisk_method"] = "reuse fixture"
        self.assertTrue(self.launch()["complete"])

    def test_asset_digest_request_is_verified(self):
        self.spec["env"]["tests"] = "f" * 64
        r = self.launch()
        self.assertFalse(r["complete"])
        self.assertIn("tests digest mismatch", r["issues"])

    def test_declared_expected_inventory_cannot_be_ignored(self):
        (self.d / "list").write_text("mm:a\n")
        self.spec["scope"] = "full"
        r = self.launch()
        self.assertFalse(r["complete"])
        self.assertEqual(r["inventory_source"], "mismatch")
