import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.fixture import fixture
from ksledger import store


class CaseIdentityTest(unittest.TestCase):
    def test_pointer_masking_skip_payload_pairs_by_name_not_ordinal(self):
        from ksledger import campaign, serial

        entry = "riscv:pointer_masking"
        other = "riscv:other"
        name = "PMLEN=0 PR_GET_TAGGED_ADDR_CTRL"
        catalog = {}
        outputs = {}

        def ingest(run_id, verdicts):
            tap = [
                "1..2",
                "# selftests: riscv: pointer_masking",
                "# 1..2",
                *verdicts,
                "ok 1 selftests: riscv: pointer_masking",
                "# selftests: riscv: other",
                "# 1..1",
                f"# ok 1 # SKIP {name}",
                "ok 2 selftests: riscv: other",
                "# KSELFTEST-DONE",
            ]
            parsed = serial.parse(tap, [entry, other], done=tap[-1], detailed=True)
            run = dict(
                parsed,
                id=run_id,
                installed=[entry, other],
                planned=[entry, other],
                base=None,
                complete=not parsed["issues"],
                actual_serial_sha256="",
                platform="rv64",
                profile="default",
                env={"tests": "fixture"},
            )
            outputs[run_id] = campaign.results(run, catalog)
            return run

        before = ingest("A", [f"# ok 1 # SKIP {name}", "# ok 2 # SKIP dependency unavailable"])
        after = ingest("B", ["# ok 1 another", f"# ok 2 {name}"])
        diff = campaign.difference(before, after, outputs, catalog, {"A": {}, "B": {}})
        observations = next(
            row for row in diff["changes"] if row["case_id"] == campaign.identity(entry, [name])
        )
        self.assertEqual((observations["kind"], observations["comparable"]), ("coverage", True))
        self.assertEqual(
            [
                (observations[side]["status"], observations[side]["evidence"]["end"])
                for side in ("before", "after")
            ],
            [("SKIP", 4), ("PASS", 5)],
        )
        self.assertEqual(observations["before"]["identity_source"], "skip_payload")
        cases = outputs["A"]["cases"]
        self.assertNotIn(campaign.identity(other, [name]), cases)
        self.assertNotIn(campaign.identity(entry, ["dependency unavailable"]), cases)

    def test_child_with_missing_parent_does_not_shadow_direct_result(self):
        from ksledger import campaign, serial

        tap = """1..1
# selftests: mm: a
# 1..1
# ok 1 same
# # KTAP version 1
# # 1..1
# # not ok 1 same
ok 1 mm:a
# KSELFTEST-DONE
"""
        result = serial.parse(
            tap.splitlines(), ["mm:a"], done="# KSELFTEST-DONE", detailed=True
        )
        run = dict(
            result,
            id="A",
            installed=["mm:a"],
            planned=["mm:a"],
            base=None,
            complete=not result["issues"],
            actual_serial_sha256="",
        )
        catalog = {}
        cases = campaign.results(run, catalog)["cases"]
        direct = cases["mm:a/same"]
        self.assertEqual((direct["status"], direct["evidence"]["end"]), ("PASS", 4))
        orphan = next(row for row in cases.values() if row["status"] == "AMBIGUOUS")
        self.assertEqual(
            [(row["status"], row["evidence"]["end"]) for row in orphan["observations"]],
            [("FAIL", 7)],
        )


class CampaignTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        fixture(self.root)
        self.site = self.root / "history"

    def cli(self, baseline="A", seed="0", rc=0):
        out = subprocess.run(
            [
                sys.executable,
                "-B",
                "-S",
                "-m",
                "ksledger",
                "--root",
                str(self.root),
                "report",
                "--baseline",
                baseline,
            ],
            check=False,
            capture_output=True,
            text=True,
            env={"PYTHONHASHSEED": seed, "LC_ALL": "C.UTF-8"},
        )
        self.assertEqual(out.returncode, rc, out.stdout + out.stderr)

    def test_recipe_metadata(self):
        m = store.read(self.root / "runs/B/manifest.json")
        self.assertEqual(m["actual"]["verdict_entries"], ["riscv:vector"])
        self.assertEqual(m["requested_scope"], "riscv")
        self.assertEqual(
            store.read(self.root / "runs/D/manifest.json")["actual"]["verdict_entries"],
            [],
        )

    def test_fixed_baseline(self):
        self.cli()
        o = store.read(self.site / "overview.json")
        self.assertEqual(o["trend"], ["A", "C"])
        self.assertEqual((o["latest_attempt"], o["latest_comparable"]), ("D", "C"))
        self.assertEqual(o["denominator"], 3)
        self.assertEqual(o["delta_pp"], 33.33)
        self.assertEqual(o["runs"]["B"]["counts"], {"PASS": 1, "OUT_OF_SCOPE": 2})
        self.assertEqual(o["runs"]["D"]["missing"], 1)
        self.assertEqual(o["runs"]["D"]["execution_status"], "build_failed")
        self.assertEqual(o["summary"]["recovered"], ["riscv:vector"])
        self.assertEqual(
            o["runs"]["B"]["local_gains"],
            ["riscv:vector", "riscv:vector/registers/initial"],
        )
        self.assertFalse((self.site / "diffs/C/D/diff.json").exists())
        d = store.read(self.site / "diffs/A/C/diff.json")
        self.assertEqual((d["base_run"], d["head_run"]), ("A", "C"))
        self.assertEqual(d["config_diff"], ["CONFIG_V: n → y"])
        sub = d["changes"][1]
        self.assertEqual(sub["before"]["reason"], "SKIP unavailable")
        self.assertEqual(sub["after"]["evidence"]["end"], 7)
        self.assertEqual(sub["case_id"], "riscv:vector/registers/initial")
        self.assertEqual(sub["kind"], "coverage")
        self.cli("B", rc=1)
        self.cli("D", rc=1)
        self.cli("missing", rc=1)
        self.assertEqual(store.read(self.site / "overview.json"), o)

    def test_rebuild_and_links(self):
        from ksledger.report import key

        def hashes(folder):
            return {
                p.relative_to(folder): store.digest(p) for p in folder.rglob("*") if p.is_file()
            }

        sealed = hashes(self.root / "runs")
        self.cli()
        first = hashes(self.site)
        chart = (self.site / "trend.svg").read_text()
        self.assertIn('href="run-C.html"', chart)
        self.assertNotIn('href="run-B.html"', chart)
        self.assertIn(chart, (self.site / "index.html").read_text())
        cid = "riscv:vector/registers/initial"
        case = "case-" + key(cid) + ".html"
        page = (self.site / case).read_text()
        self.assertIn("run-C.html#", page)
        self.assertIn("evidence/A/lines/1.html#L7", page)
        self.assertIn("evidence/C/lines/1.html#L7", page)
        self.assertIn("UNOBSERVED", page)
        run = (self.site / "run-C.html").read_text()
        self.assertIn(case, run)
        self.assertIn("CONFIG_V: n → y", run)
        self.assertIn("build_failed", (self.site / "run-D.html").read_text())
        self.cli(seed="42")
        self.assertEqual(hashes(self.site), first)
        self.assertEqual(hashes(self.root / "runs"), sealed)

    def test_targeted_page_keeps_selected_results_ahead_of_outside_scope(self):
        self.cli()
        pair = store.read(self.site / "diffs/A/B/diff.json")
        selected = next(row for row in pair["changes"] if row["case_id"] == "riscv:vector")
        outside = next(row for row in pair["changes"] if row["case_id"] == "mm:alloc")
        page = (self.site / "run-B.html").read_text()
        visible, separator, collapsed = page.partition('<details><summary>范围外的对照项')
        self.assertTrue(separator)
        self.assertIn("2 个固定入口不在本轮范围", visible)
        self.assertIn("不进入全量趋势", visible)
        self.assertIn(f'id="{selected["ref"]}"', visible)
        self.assertIn('href="evidence/A/lines/1.html#L9"', visible)
        self.assertIn('href="evidence/B/lines/1.html#L9"', visible)
        self.assertNotIn("OUT_OF_SCOPE", visible)
        hidden, _, tail = collapsed.partition("</details>")
        self.assertIn(f'id="{outside["ref"]}"', hidden)
        self.assertNotIn("OUT_OF_SCOPE", tail)

        failed = (self.site / "run-D.html").read_text()
        self.assertIn("UNOBSERVED", failed)
        self.assertNotIn("OUT_OF_SCOPE", failed)


    def test_incompatible_and_partial_attempts(self):
        from examples.fixture import FULL
        from ksledger import recipe
        from ksledger.report import key

        path = self.root / "x.json"
        source = self.root / "runs/A"
        spec = store.read(source / "recipe.json")
        spec["paths"] = {
            "kernel": "runs/A/config.txt",
            "ramdisk": "runs/A/config.txt",
            "config": "runs/A/config.txt",
            "tests": "bundle",
            "inventory": "runs/A/kselftest-list.txt",
        }
        spec.update(
            compare_to="A",
            change={"kind": "reverted", "title": "Revert <tag>", "what": "test", "why": "check"},
        )
        for k, platform, tap in [
            ("other", "board", FULL),
            ("cut", "rv64 · synthetic", FULL.split("ok 2 selftests")[0]),
            ("changed", "rv64 · synthetic", FULL),
            (
                "skip",
                "rv64 · synthetic",
                "1..3\nok 1 selftests: riscv: vector # SKIP missing\nnot ok 2 selftests: mm: alloc # exit 1\nok 3 selftests: mm: map # SKIP unsupported\n# KSELFTEST-DONE\n",
            ),
        ]:
            (self.root / "bundle").write_text("different" if k == "changed" else "fixture tests")
            spec.update(id=k, platform=platform)
            store.save(path, spec)
            recipe.run(self.root, path, [sys.executable, "-c", f"print({tap!r},end='')"], 5)
        self.cli()
        o = store.read(self.site / "overview.json")
        self.assertEqual(o["trend"], ["A", "C", "skip"])
        self.assertIn("platform", o["runs"]["other"]["excluded"])
        self.assertIn("test_definition", o["runs"]["changed"]["excluded"])
        self.assertEqual(o["runs"]["cut"]["missing"], 2)
        self.assertEqual(o["summary"]["regression_candidate"], ["mm:alloc"])
        self.assertEqual(o["summary"]["now_skipped"], ["riscv:vector"])
        self.assertEqual(o["runs"]["B"]["confirmed_by"]["riscv:vector"], "C")
        page = (self.site / ("case-" + key("riscv:vector/registers/initial") + ".html")).read_text()
        self.assertIn("UNOBSERVED", page.split('href="run-skip.html"')[-1])
        self.assertNotIn("<tag>", page)
        self.assertIn('href="run-C.html#vs-A"', page)
        self.assertNotIn(
            "possible_rename_unpaired", store.read(self.site / "diffs/A/cut/diff.json")["warnings"]
        )

    def test_verify_published_history(self):
        self.cli()

        def verify():
            return subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "ksledger",
                    "--root",
                    str(self.root),
                    "verify",
                    "--baseline",
                    "A",
                ],
                capture_output=True,
                text=True,
                check=False,
            )

        p = verify()
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        (self.site / "trend.svg").write_text("edited")
        self.assertIn("trend.svg", verify().stdout)

    def test_change_index_and_manifest_contract(self):
        from ksledger.__main__ import main

        diff, rc = main(["--root", str(self.root), "diff", "A", "C"])
        assert isinstance(diff, dict)
        self.assertEqual((rc, diff["base_run"], diff["head_run"]), (0, "A", "C"))
        self.cli()
        page = (self.site / "run-C.html").read_text()
        self.assertIn('href="evidence/A/config.txt"', page)
        self.assertIn('href="evidence/C/config.txt"', page)
        self.assertIn('href="run-C.html"', (self.site / "run-B.html").read_text())
        self.assertEqual(
            store.read(self.site / "diffs/A/B/diff.json")["changes"][0]["case_id"], "mm:alloc"
        )
