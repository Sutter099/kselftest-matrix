import json
import sys
import tempfile
import unittest
from pathlib import Path

from ksledger import store


class LedgerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "ledger"
        self.serial = self.tmp / "capture.txt"
        self.config = self.tmp / "config"
        self.config.write_text("# CONFIG_A is not set\nCONFIG_B=m\n")
        self.log = (
            "boot\r\nTAP version 13\r\n1..2\r\n# selftests: mm: run.sh\r\n"
            "# 1..2\r\n# ok 1 - first # SKIP missing\r\n# ok 2 - second\r\n"
            "ok 1 selftests: mm: run.sh\r\nnot ok 2 selftests: net/ipv6: a # exit=1\r\n# KSELFTEST-DONE\r\n"
        )
        self.serial.write_bytes(self.log.encode())
        self.spec: dict = {
            "id": "r1",
            "scope": "full",
            "profile": "default",
            "platform": "rv64",
            "version": "v1",
            "installed": ["mm:run.sh", "net/ipv6:a"],
            "planned": ["mm:run.sh", "net/ipv6:a"],
            "env": {
                "kernel": "image",
                "tests": "ksft",
                "ramdisk": "rootfs",
                "toolchain": "gcc",
                "command": "run",
            },
            "change": {
                "kind": "baseline",
                "title": "Baseline",
                "what": "Stock kit",
                "why": "Measure",
            },
        }

    def add(self):
        return store.record(self.root, self.spec, self.config, serial=self.serial)

    def test_done_before_trailing_plan_does_not_close_run(self):
        self.serial.write_text(self.log.replace("1..2\r\n# selftests", "# selftests") + "1..2\n")
        self.assertFalse(self.add()["complete"])

    def test_guest_bindings_must_precede_completion(self):
        self.spec["bind_guest"] = True
        frame = f"IKCONFIG_SHA256 {store.digest(self.config)}  -\n"
        frame += "INSTALLED_BEGIN\nmm:run.sh\nnet/ipv6:a\nINSTALLED_END\n"
        self.serial.write_bytes((self.log + frame).encode())
        late = self.add()
        self.assertFalse(late["complete"])
        self.assertIn("guest bindings after completion marker", late["issues"])
        self.assertIn("missing guest bindings", late["issues"])

        self.spec["id"] = "r2"
        self.serial.write_bytes((frame + self.log).encode())
        self.assertTrue(self.add()["complete"])

    def test_invalid_inventory_frame_never_counts_as_absent(self):
        for n, frame in enumerate(
            [
                "INSTALLED_BEGIN\nINSTALLED_END\n",
                "INSTALLED_END\n",
                "INSTALLED_BEGIN\nINSTALLED_BEGIN\nmm:run.sh\nnet/ipv6:a\nINSTALLED_END\n",
            ]
        ):
            self.spec["id"] = f"bad-{n}"
            self.serial.write_text(frame + self.log)
            self.assertFalse(self.add()["complete"])

    def test_change_in_coverage_even_without_named_subtests(self):
        from ksledger.compare import compare

        simple = self.log.split("# 1..2")[0] + self.log[self.log.index("ok 1 selftests") :]
        self.serial.write_text(simple)
        self.add()
        self.spec.update(id="r2", base="r1")
        self.serial.write_text(
            simple.replace("ok 1 selftests", "# 1..0 # SKIP unavailable\nok 1 selftests")
        )
        self.add()
        d = compare(*store.load(self.root)["runs"])
        self.assertFalse(d["entries"] or d["subs"])
        self.assertEqual(d["flag_changes"], {"mm:run.sh": [[], ["hidden_skip"]]})

    def test_inadvertent_config_drift_visible(self):
        self.add()
        self.spec.update(id="r2", base="r1")
        self.config.write_text("CONFIG_A=y\nCONFIG_B=m\n")
        self.add()
        latest = store.load(self.root)["runs"][-1]
        self.assertEqual(latest["unexplained_config"], ["CONFIG_A"])
        self.assertTrue(any("CONFIG_A" in x for x in latest["caveats"]))

    def test_serial_is_lossless_and_sealed(self):
        self.add()
        data = store.load(self.root)
        self.assertEqual(data["current"], "r1")
        row = data["runs"][0]["entries"]["mm:run.sh"]
        self.assertEqual((row["line"], row["subs"][0]["status"]), (8, "SKIP"))
        with self.assertRaises(ValueError):
            self.add()
        (self.root / "runs/r1/config.txt").write_text("CONFIG_C=y")
        with self.assertRaisesRegex(ValueError, "config.txt"):
            store.load(self.root)

    def test_failed_preflight_archived_without_launching(self):
        self.spec["env"].pop("command")
        self.spec.update(requires={"CONFIG_A": "y"}, config_reasons={"CONFIG_A": "enable feature"})
        result = store.record(self.root, self.spec, self.config, command=["not-an-executable"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["entries"]["mm:run.sh"]["status"], "CONFIG_UNMET")
        self.assertIsNone(store.load(self.root)["current"])

    def test_guest_binding_and_incomplete_capture(self):
        self.serial.write_text("IKCONFIG_SHA256 " + "0" * 64 + "  -\n" + self.log)
        self.assertFalse(self.add()["complete"])
        self.spec["id"] = "r2"
        self.serial.write_text(self.log.split("# KSELFTEST-DONE")[0])
        self.assertFalse(self.add()["complete"])
        self.spec["id"] = "r3"
        self.assertFalse(
            store.record(
                self.root,
                self.spec,
                self.config,
                command=[sys.executable, "-c", "print(" + repr(self.log) + ");raise SystemExit(3)"],
            )["complete"]
        )
        self.assertEqual(len(store.load(self.root)["runs"]), 3)

    def test_missing_explanation_and_wrong_scope_block_recording(self):
        self.spec.update(scope="full", planned=["mm:run.sh"])
        with self.assertRaises(ValueError):
            self.add()
        self.spec.update(scope="targeted", requires={"CONFIG_A": "y"})
        with self.assertRaisesRegex(ValueError, "config_reasons"):
            self.add()

    def test_collection_track_disjoint_targeted_subsets_do_not_qualify(self):
        from ksledger.compare import collection_history

        self.spec.update(scope="targeted", installed=["mm:a", "mm:b"], planned=["mm:a"])
        self.serial.write_text("1..1\nok 1 selftests: mm: a\n# KSELFTEST-DONE\n")
        self.assertTrue(self.add()["complete"])
        self.spec.update(id="r2", base="r1", planned=["mm:b"])
        self.serial.write_text("1..1\nok 1 selftests: mm: b\n# KSELFTEST-DONE\n")
        self.assertTrue(self.add()["complete"])
        point = collection_history(store.load(self.root)["runs"])["mm"][1]
        self.assertEqual(point["delta"]["paired"], 0)
        self.assertEqual(point["delta"]["paired_subs"], 0)
        self.assertFalse(point["qualified"])

    def test_collection_track_uses_explicit_base_and_exact_scope(self):
        self.add()
        self.spec.update(id="net", base="r1", scope="targeted", planned=["net/ipv6:a"])
        self.serial.write_text("1..1\nok 1 selftests: net/ipv6: a\n# KSELFTEST-DONE\n")
        self.add()
        self.spec.update(id="mixed", base="r1", scope="full", planned=self.spec["installed"])
        self.serial.write_text(
            self.log.replace(" # SKIP missing", "")
            .replace("not ok 2", "ok 2")
            .replace(" # exit=1", "")
        )
        self.add()
        self.spec.update(id="gap", base="net")
        self.add()
        self.spec.update(id="partial", base="mixed")
        self.serial.write_text(self.log.split("not ok")[0])
        self.add()
        from ksledger import compare

        self.assertTrue(hasattr(compare, "collection_history"))
        tracks = compare.collection_history(store.load(self.root)["runs"])
        self.assertEqual([p["id"] for p in tracks["mm"]], ["r1", "mixed", "gap", "partial"])
        first, mixed, gap, partial = tracks["mm"]
        self.assertIsNone(first["delta"])
        self.assertEqual(mixed["entries"], {"PASS": 1})
        self.assertEqual(mixed["subs"], {"PASS": 2})
        self.assertEqual(mixed["base"], "r1")
        self.assertEqual(mixed["delta"]["entries"], {})
        self.assertEqual(mixed["delta"]["subs"], {"SKIP→PASS": 1})
        self.assertEqual(mixed["delta"]["rows"][0]["name"], "first")
        self.assertEqual(tracks["net/ipv6"][2]["delta"]["entries"], {"FAIL→PASS": 1})
        self.assertIsNone(gap["delta"])
        self.assertEqual(gap["base"], "net")
        self.assertFalse(partial["complete"])
        self.assertEqual(partial["delta"]["subs"], {"PASS→SKIP": 1})
        self.assertFalse(partial["qualified"])
        from ksledger import report

        site = report.publish(self.root)
        name = f"history-{report.key('mm')}.md"
        self.assertTrue((site / name).is_file())
        page = (site / name).read_text()
        for text in (
            "SKIP→PASS 1",
            "PASS→SKIP 1",
            "Baseline did not select this collection",
            "Observation only",
            "mm:run.sh / first",
            "#L6",
        ):
            self.assertIn(text, page)
        self.assertNotIn("net/ipv6:a", page)
        self.assertIn(name, (site / f"collection-r1-{report.key('mm')}.md").read_text())
        ledger = json.loads((site / "ledger.json").read_text())
        self.assertEqual(ledger["tracks"]["mm"][1]["delta"]["subs"], {"SKIP→PASS": 1})
        self.assertIsNone(ledger["tracks"]["mm"][2]["delta"])

    def test_config_diff_and_target_scope(self):
        self.add()
        self.spec.update(
            id="r2",
            base="r1",
            scope="targeted",
            planned=["mm:run.sh"],
            change={
                "kind": "config",
                "title": "Enable A",
                "what": "A=y",
                "why": "unlock first",
                "targets": ["mm:run.sh"],
                "explanation": {"mm:run.sh": "requires A"},
            },
            requires={"CONFIG_A": "y"},
            config_reasons={"CONFIG_A": "driver"},
        )
        self.config.write_text("CONFIG_A=y\n")
        self.serial.write_text(
            self.log.replace("1..2\r\n# selftests", "1..1\r\n# selftests")
            .replace("not ok 2 selftests: net/ipv6: a # exit=1\r\n", "")
            .replace(" # SKIP missing", "")
        )
        self.add()
        data = store.load(self.root)
        self.assertEqual(data["current"], "r1")
        self.assertEqual(
            data["runs"][1]["config_diff"], ["CONFIG_A: n → y", "CONFIG_B: m → ABSENT"]
        )
        self.assertTrue(data["runs"][1]["complete"])
        from ksledger.compare import compare

        d = compare(*data["runs"])
        self.assertEqual(d["entries"], {})
        self.assertEqual(d["subs"], {"SKIP→PASS": 1})
        self.assertEqual(d["paired"], 1)
        self.assertEqual(d["rows"][0]["name"], "first")
        self.assertEqual(d["rows"][0]["category"], "coverage")
        self.assertEqual(d["rows"][-1]["category"], "one_side")

        from ksledger import report

        site = report.publish(self.root)
        diff = (site / "diff-r2.md").read_text()
        self.assertIn(f"test-{report.key('net/ipv6:a')}.md#r1)", diff)

    def test_duplicate_child_and_lost_result_not_counted_as_changes(self):
        self.add()
        self.spec.update(id="r2", base="r1")
        self.serial.write_text(self.log.replace("2 - second", "2 - first").split("not ok")[0])
        self.add()
        from ksledger.compare import compare

        d = compare(*store.load(self.root)["runs"])
        self.assertFalse(d["subs"] or d["entries"])
        self.assertEqual(d["paired"], 1)
        self.assertTrue(d["warnings"])
        self.assertEqual({r["category"] for r in d["rows"]}, {"ambiguous", "one_side", "missing"})

    def test_report_rebuild_verifies_all_evidence_and_escapes(self):
        from ksledger import report

        self.spec["change"]["title"] = "</script><img src=test>"
        self.serial.write_bytes(b"blank\n" * 1000 + self.log.encode())
        self.add()
        site = report.publish(self.root)
        self.assertEqual((site / "evidence/r1/serial.txt").read_bytes(), self.serial.read_bytes())
        self.assertNotIn("</script><img src=test>", (site / "index.html").read_text())
        self.assertIn('id="L1008"', (site / "evidence/r1/lines/2.html").read_text())
        self.assertIn("mm:run.sh", (site / "entries.csv").read_text())
        self.assertIn("net/ipv6", (site / "README.md").read_text())
        report.verify(self.root)
        (site / "README.md").write_text("changed")
        with self.assertRaisesRegex(ValueError, "README.md"):
            report.verify(self.root)
        report.publish(self.root)
        report.verify(self.root)

    def test_publish_retires_only_managed_history_and_keeps_one_verified_site(self):
        from ksledger import report

        self.add()
        versions = self.root / ".reports"
        versions.mkdir()
        old = versions / "history-snapshot-old"
        old.mkdir()
        (old / "index.html").write_text("obsolete report")
        history = self.root / "history"
        history.symlink_to(old.relative_to(self.root))
        site = report.publish(self.root)
        self.assertEqual(site, self.root / "site")
        self.assertFalse(history.is_symlink())
        self.assertFalse(old.exists())
        self.assertTrue((site / "runs.html").is_file())
        report.verify(self.root)
        unrelated = self.tmp / "user-history"
        unrelated.mkdir()
        (unrelated / "keep.txt").write_text("user data")
        history.symlink_to(unrelated)
        report.publish(self.root)
        self.assertTrue(history.is_symlink())
        self.assertEqual((history / "keep.txt").read_text(), "user data")

    def test_english_site_preserves_evidence_and_exports_attempt_rates(self):
        from examples.fixture import LEGACY_NOTICE
        from ksledger import report

        self.spec["notice"] = LEGACY_NOTICE
        self.spec["change"]["why"] = "未记录"
        self.add()
        self.spec.update(id="r2", scope="targeted", planned=["mm:run.sh"])
        self.serial.write_text("1..1\n# Guest text: 原文保留\n# KSELFTEST-DONE\n")
        self.add()
        site = report.publish(self.root)
        for file in ("index.html", "README.md", "run-r2.md", "entries.csv", "ledger.json"):
            self.assertNotRegex((site / file).read_text(), r"[\u3400-\u9fff]")
        page = (site / "index.html").read_text()
        self.assertIn('<html lang="en">', page)
        self.assertIn("Full runs cover the installed KernelCI registry", page)
        ledger = store.read(site / "ledger.json")
        self.assertEqual(ledger["attempts"]["r1"]["pass_rate"], 50.0)
        self.assertEqual(ledger["attempts"]["r2"]["denominator"], 1)
        self.assertIsNone(ledger["attempts"]["r2"]["pass_rate"])
        readme = (site / "README.md").read_text()
        self.assertIn("| Targeted | Incomplete | 0 | 1 | 2 | 1 | N/A |", readme)
        entry = (site / f"test-{report.key('mm:run.sh')}.md").read_text()
        self.assertIn("No usable verdict for this entry", entry)
        self.assertIn("[Raw serial log for r2](evidence/r2/serial.txt)", entry)
        self.assertIn("| Entry verdict | 0 | 0 | 0 | 0 |", entry)
        log = site / "evidence/r2"
        self.assertEqual((log / "serial.txt").read_bytes(), self.serial.read_bytes())
        lines = (log / "lines/1.html").read_text()
        self.assertIn('<html lang="en">', lines)
        self.assertIn("Raw serial log", lines)
        self.assertIn("原文保留", lines)

    def test_cli_import_search_and_diff(self):
        import subprocess

        def call(*argv, rc=0):
            p = subprocess.run(
                [sys.executable, "-B", "-m", "ksledger", "--root", self.root, *argv],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(p.returncode, rc, p.stderr)
            return json.loads(p.stdout)

        path = self.tmp / "spec.json"
        path.write_text(json.dumps(self.spec))
        call("ingest", path, "--config", self.config, "--serial", self.serial)
        self.spec.update(id="r2", base="r1")
        path.write_text(json.dumps(self.spec))
        self.serial.write_text(self.log.replace(" # SKIP missing", ""))
        self.assertEqual(
            call("ingest", path, "--config", self.config, "--serial", self.serial)["delta"]["subs"],
            {"SKIP→PASS": 1},
        )
        self.assertEqual(call("env", "v1", "--manifest-only")[1]["id"], "r2")
        self.assertEqual(call("audit", "r2")["pending"][0]["name"], "first")
        note = {
            "id": "n1",
            "run": "r2",
            "author": "tester",
            "entry": "mm:run.sh",
            "sub": "first",
            "confidence": "observed",
            "reason": "ran first",
            "lines": [6],
        }
        path.write_text(json.dumps(note))
        call("annotate", path)
        self.assertEqual(call("audit", "r2")["pending"], [])
        self.assertEqual(call("audit", "r2")["cited"][0]["name"], "first")
        path.write_text(json.dumps(self.spec))
        self.assertEqual(call("verify")["runs"], 2)
        self.assertEqual(call("env", "v1")[0]["env"]["kernel"], "image")
        self.assertEqual(call("diff", "r1", "r2")["paired"], 2)
        track = call("collection", "mm")
        self.assertEqual([row["id"] for row in track], ["r1", "r2"])
        self.assertEqual(track[-1]["delta"]["subs"], {"SKIP→PASS": 1})
        self.assertEqual(track[-1]["change"]["what"], "Stock kit")
        call("collection", "absent", rc=1)
        self.assertEqual(call("history", "mm:run.sh", "--sub", "first")[1]["status"], "PASS")
        self.assertEqual(call("history", "mm:run.sh", "--sub", "first")[0]["line"], 6)
        call("ingest", path, "--config", self.config, "--serial", self.serial, rc=1)
        call("verify", "--head", "wrong", rc=1)

    def test_annotation_is_post_run_evidence_not_a_verdict(self):
        from ksledger import report

        self.add()
        note = {
            "id": "note1",
            "run": "r1",
            "entry": "mm:run.sh",
            "sub": "first",
            "author": "agent",
            "reason": "missing support",
            "confidence": "observed",
            "lines": [6],
        }
        store.annotate(self.root, note)
        with self.assertRaises(ValueError):
            store.annotate(self.root, dict(note, id="bad", lines=[4000]))
        with self.assertRaises(ValueError):
            store.annotate(self.root, dict(note, id="bad", sub="ghost"))
        data = store.load(self.root)
        self.assertEqual(data["runs"][0]["reviews"][0]["reason"], "missing support")
        self.assertEqual(data["runs"][0]["entries"]["mm:run.sh"]["subs"][0]["status"], "SKIP")
        site = report.publish(self.root)
        self.assertIn(
            "missing support", (site / ("test-" + report.key("mm:run.sh") + ".md")).read_text()
        )
        report.verify(self.root)
