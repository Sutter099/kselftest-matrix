import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from examples.fixture import fixture
from ksledger import store


class CaseIdentityTest(unittest.TestCase):
    def test_allocinfo_legacy_and_standard_results_share_identity_across_runs(self):
        from ksledger import campaign, serial

        entry = "alloc_tag:allocinfo_ioctl_test"
        names = ["test_filename_filter", "test_function_filter", "test_size_filter", "test_lineno_filter"]
        catalog, outputs = {}, {}

        def ingest(rid, order, standard=False):
            lines = ["1..1", "# selftests: alloc_tag: allocinfo_ioctl_test", "# 1..4"]
            if rid != "A":
                lines.append("# # additional diagnostic shifts source lines")
            for number, name in enumerate(order, 1):
                if standard:
                    verdict = (f"not ok {number} {name}" if name == "test_function_filter"
                               else f"ok {number} {name}" +
                               (" # SKIP unavailable" if name == "test_size_filter" else ""))
                else:
                    verdict = f"ok {number} # SKIP Skipping {name}"
                lines.append("# " + verdict)
            lines.extend(["ok 1 selftests: alloc_tag: allocinfo_ioctl_test", "# KSELFTEST-DONE"])
            parsed = serial.parse(lines, [entry], done=lines[-1], detailed=True)
            run = dict(parsed, id=rid, installed=[entry], planned=[entry], base=None,
                       complete=not parsed["issues"], actual_serial_sha256="", platform="rv64",
                       profile="default", env={"tests": "fixture"})
            outputs[rid] = campaign.results(run, catalog)
            return run

        a = ingest("A", names)
        b = ingest("B", list(reversed(names)))
        c = ingest("C", list(reversed(names)), standard=True)
        self.assertEqual(set(catalog), {campaign.identity(entry), *(
            campaign.identity(entry, [name]) for name in names
        )})
        for run, expected in [(b, ["SKIP"] * 4), (c, ["PASS", "FAIL", "SKIP", "PASS"])]:
            diff = campaign.difference(a, run, outputs, catalog, configs={"A": {}, run["id"]: {}})
            rows = {row["case_id"]: row for row in diff["changes"]}
            for index, (name, status) in enumerate(zip(names, expected)):
                cid = campaign.identity(entry, [name])
                before = outputs["A"]["cases"][cid]
                after = outputs[run["id"]]["cases"][cid]
                self.assertEqual((before["status"], after["status"]), ("SKIP", status))
                self.assertEqual(before["reason"], f"SKIP Skipping {name}")
                self.assertEqual(before["evidence"]["end"], 4 + index)
                self.assertEqual(after["evidence"]["end"], 8 - index)
                if run is b:
                    self.assertNotIn(cid, rows)  # Line/ordinal changes are not test changes.
                else:
                    self.assertTrue(rows[cid]["comparable"])
                    self.assertEqual((rows[cid]["before"], rows[cid]["after"]), (before, after))

    def test_case_labels_decode_components_once_without_changing_links(self):
        from html import escape

        from ksledger.campaign import identity
        from ksledger.report import key
        from ksledger.views import case_label, case_link

        for path in (["PMLEN=13 validity"], ["literal%3D / <tag>&", "child"]):
            with self.subTest(path=path):
                cid = identity("riscv:pointer_masking", path)
                label = "riscv:pointer_masking / " + " / ".join(path)
                self.assertEqual(case_label(cid), label)
                self.assertEqual(
                    case_link(cid),
                    f'<a href="case-{key(cid)}.html">{escape(label)}</a>',
                )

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
        self.site = self.root / "site"

    def cli(self, baseline=None, seed="0", rc=0):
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
                *(["--baseline", baseline] if baseline is not None else []),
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
        audit = o["fixed_baseline"]
        self.assertEqual(o["schema"], "ksledger.overview/3")
        self.assertEqual(audit["baseline"], "A")
        self.assertEqual((o["latest_complete_full"], o["collection_run"]), ("C", "C"))
        self.assertEqual(audit["trend"], ["A", "C"])
        self.assertEqual((o["latest_attempt"], audit["latest_comparable"]), ("D", "C"))
        self.assertEqual(audit["denominator"], 3)
        self.assertEqual(audit["delta_pp"], 33.33)
        self.assertEqual(audit["runs"]["B"]["counts"], {"PASS": 1, "OUT_OF_SCOPE": 2})
        self.assertEqual(o["runs"]["D"]["missing"], 1)
        self.assertEqual(o["runs"]["D"]["execution_status"], "build_failed")
        self.assertEqual(audit["summary"]["recovered"], ["riscv:vector"])
        self.assertEqual(
            audit["runs"]["B"]["local_gains"],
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
        for rid in "ABCD":
            self.assertIn(f'href="run-{rid}.html"', chart)
        self.assertIn("B · fixture-1 · Targeted · Complete · 1/1", chart)
        self.assertIn("D · fixture-1 · Targeted · Incomplete · No entry verdicts · N/A", chart)
        self.assertIn(chart, (self.site / "index.html").read_text())
        cid = "riscv:vector/registers/initial"
        case = "case-" + key(cid) + ".html"
        page = (self.site / case).read_text()
        self.assertIn("run-C.html#", page)
        self.assertIn("evidence/A/lines/1.html#L7", page)
        self.assertIn("evidence/C/lines/1.html#L7", page)
        self.assertIn("UNOBSERVED", page)
        latest = page.split('<section class="latest">', 1)[1].split("</section>", 1)[0]
        self.assertIn("No usable verdict for this case", latest)
        self.assertIn('href="evidence/D/serial.txt"', latest)
        self.assertNotIn('href="evidence/C/', latest)
        run = (self.site / "run-C.html").read_text()
        self.assertIn(case, run)
        self.assertIn("CONFIG_V: n → y", run)
        self.assertIn("build_failed", (self.site / "run-D.html").read_text())
        for filename in ("README.md", "entries.csv", "subtests.csv", "ledger.json"):
            self.assertIn(f'href="{filename}"', run)
            self.assertTrue((self.site / filename).is_file())
        self.cli(seed="42")
        self.assertEqual(hashes(self.site), first)
        self.assertEqual(hashes(self.root / "runs"), sealed)

    def test_targeted_page_keeps_selected_results_ahead_of_outside_scope(self):
        self.cli()
        pair = store.read(self.site / "diffs/A/B/diff.json")
        selected = next(row for row in pair["changes"] if row["case_id"] == "riscv:vector")
        outside = next(row for row in pair["changes"] if row["case_id"] == "mm:alloc")
        page = (self.site / "run-B.html").read_text()
        visible, separator, collapsed = page.partition('<details><summary>Out-of-scope comparisons')
        self.assertTrue(separator)
        self.assertIn("2 fixed-baseline entries out of scope", visible)
        self.assertIn("Not a full-suite result", visible)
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
        from runpy import run_path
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
                "expanded",
                "rv64 · synthetic",
                "1..4\nok 1 selftests: riscv: vector\nnot ok 2 selftests: mm: alloc # exit 1\n"
                "ok 3 selftests: mm: map # SKIP unsupported\nnot ok 4 selftests: added: new # TIMEOUT 5s\n# KSELFTEST-DONE\n",
            ),
            (
                "skip",
                "rv64 · synthetic",
                "1..3\nok 1 selftests: riscv: vector # SKIP missing\nnot ok 2 selftests: mm: alloc # exit 1\nok 3 selftests: mm: map # SKIP unsupported\n# KSELFTEST-DONE\n",
            ),
        ]:
            (self.root / "bundle").write_text("different" if k in {"changed", "expanded"} else "fixture tests")
            inventory = self.root / "inventory"
            inventory.write_bytes((source / "kselftest-list.txt").read_bytes() + (b"added:new\n" if k == "expanded" else b""))
            spec["paths"]["inventory"] = "inventory"
            spec.update(id=k, platform=platform, profile="alternate" if k == "expanded" else "default",
                        version="fixture-2" if k in {"expanded", "skip"} else "fixture-1")
            store.save(path, spec)
            recipe.run(self.root, path, [sys.executable, "-c", f"print({tap!r},end='')"], 5)
        self.cli()
        self.cli("cut", rc=1)
        o = store.read(self.site / "overview.json")
        points = o["runs"]
        audit = o["fixed_baseline"]
        self.assertEqual(o["trend"], ["A", "B", "C", "D", "other", "cut", "changed", "expanded", "skip"])
        self.assertEqual(list(points), o["trend"])
        observed = [(points[k]["version"], points[k]["denominator"], points[k]["pass_rate"])
                    for k in ("A", "B", "C", "D", "cut", "changed", "expanded", "skip")]
        self.assertEqual(observed, [
            ("fixture-1", 3, 33.33), ("fixture-1", 1, 100.0), ("fixture-1", 3, 66.67),
            ("fixture-1", 1, None), ("fixture-1", 3, 33.33), ("fixture-1", 3, 66.67),
            ("fixture-2", 4, 25.0), ("fixture-2", 3, 0.0),
        ])
        self.assertEqual((points["B"]["scope"], points["B"]["installed"]), ("targeted", 3))
        self.assertFalse(points["cut"]["complete"])
        self.assertEqual(points["cut"]["missing"], 2)
        self.assertIn("inventory_changed", points["expanded"]["changes_since_previous"])
        self.assertIn("inventory_changed", points["skip"]["changes_since_previous"])
        self.assertEqual(o["collection_run"], "skip")
        self.assertEqual(o["collections"]["mm"]["counts"], {"FAIL": 1, "SKIP": 1})
        self.assertNotIn("added", o["collections"])
        self.assertEqual(audit["trend"], ["A", "C", "skip"])
        self.assertIn("platform", audit["runs"]["other"]["excluded"])
        self.assertIn("test_definition", audit["runs"]["changed"]["excluded"])
        self.assertIn("profile", audit["runs"]["expanded"]["excluded"])
        self.assertEqual(audit["summary"]["regression_candidate"], ["mm:alloc"])
        self.assertEqual(audit["summary"]["now_skipped"], ["riscv:vector"])
        self.assertEqual(audit["runs"]["B"]["confirmed_by"]["riscv:vector"], "C")
        chart = (self.site / "trend.svg").read_text()
        self.assertIn('href="run-expanded.html"', chart)
        self.assertIn("expanded · fixture-2 · Full · Complete · 1/4", chart)
        self.assertIn("skip · fixture-2 · Full · Complete · 0/3", chart)
        overview = (self.site / "index.html").read_text()
        attempts = (self.site / "runs.html").read_text()
        self.assertIn("<td>25.00%</td>", attempts)
        self.assertIn("<td>0.00%</td>", attempts)
        self.assertIn("Inventory changed", attempts)
        self.assertNotIn("<th>Pass rate</th>", overview)
        self.assertIn("Targeted rates are not full-suite results", overview)
        export = Path(__file__).resolve().parents[1] / "experiments/rv64-6af40ed0/export.py"
        run_path(str(export))["render"](self.root)
        summary = (self.root / "SUMMARY.md").read_text()
        self.assertIn("| `mm` | 0 | 1 | 1 | 0 | 0 |", summary)
        self.assertIn("| fixture-2 | Full | Complete | 1 | 4 | 4 | 0 | 25.00% |", summary)
        self.assertNotRegex(summary, r"[\u3400-\u9fff]")
        page = (self.site / ("case-" + key("riscv:vector/registers/initial") + ".html")).read_text()
        latest = page.split('<section class="latest">', 1)[1].split("</section>", 1)[0]
        self.assertIn('href="run-skip.html"', latest)
        self.assertIn("No usable verdict for this case", latest)
        self.assertNotIn('href="evidence/C/', latest)
        self.assertNotIn("<tag>", page)
        self.assertIn('href="run-C.html#vs-A"', page)
        self.assertNotIn(
            "possible_rename_unpaired", store.read(self.site / "diffs/A/cut/diff.json")["warnings"]
        )

    def test_latest_selected_case_uses_targeted_observation_and_separate_child_totals(self):
        from examples.fixture import TRIAL
        from ksledger import recipe
        from ksledger.report import key

        spec = store.read(self.root / "runs/A/recipe.json")
        spec["paths"] = {
            k: "runs/A/config.txt" for k in ("kernel", "ramdisk", "config", "tests")
        }
        spec["paths"]["inventory"] = "runs/A/kselftest-list.txt"
        spec["change"] = {"kind": "retest", "title": "Targeted replay", "what": "Replay", "why": "Observe verdict"}
        path = self.root / "recipe.json"
        for rid, version, scope, tap in (
            ("E", "fixture-2", "riscv:vector", TRIAL.replace("ok 1 - initial", "not ok 1 - initial")),
            ("F", "fixture-3", "mm:map", "1..1\nok 1 selftests: mm: map # SKIP unsupported\n# KSELFTEST-DONE\n"),
        ):
            spec.update(id=rid, version=version, scope=scope)
            store.save(path, spec)
            recipe.run(self.root, path, [sys.executable, "-c", f"print({tap!r}, end='')"], 5)
        self.cli()

        def latest(cid):
            page = (self.site / f"case-{key(cid)}.html").read_text()
            return page.split('<section class="latest">', 1)[1].split("</section>", 1)[0]

        leaf = latest("riscv:vector/registers/initial")
        self.assertIn('<th>PASS</th><th>FAIL</th><th>SKIP</th>', leaf)
        self.assertIn('<td>Case verdict</td><td><i class="PASS">0</i></td><td><i class="FAIL">1</i>', leaf)
        self.assertIn('href="run-E.html">E</a> · fixture-2 · Targeted', leaf)
        self.assertIn('href="evidence/E/lines/1.html#L7"', leaf)
        self.assertIn('href="evidence/E/serial.txt"', leaf)
        self.assertNotIn('href="evidence/F/', leaf)
        self.assertNotIn("Observed leaf verdicts", leaf)
        entry = latest("riscv:vector")
        self.assertIn('<td>Entry verdict</td><td><i class="PASS">1</i></td>', entry)
        self.assertIn('<td>Observed leaf verdicts</td><td><i class="PASS">0</i></td><td><i class="FAIL">1</i>', entry)
        skipped = latest("mm:map")
        self.assertIn('<td><i class="SKIP">1</i></td>', skipped)
        self.assertIn('No child verdicts were observed', skipped)

    def test_unnamed_results_remain_visible_without_fake_cross_run_histories(self):
        from ksledger import recipe
        from ksledger.report import key

        spec = store.read(self.root / "runs/A/recipe.json")
        spec["paths"] = {k: "runs/A/config.txt" for k in ("kernel", "ramdisk", "config", "tests")}
        spec["paths"]["inventory"] = "runs/A/kselftest-list.txt"
        spec.update(scope="mm:map", compare_to="A", change={
            "kind": "retest", "title": "Unnamed results", "what": "Replay", "why": "Keep evidence",
        })
        tap = ("1..1\n# selftests: mm: map\n# 1..2\n"
               "# ok 1 # SKIP required feature unavailable <tag>\n# ok 2\n"
               "ok 1 selftests: mm: map\n# KSELFTEST-DONE\n")
        path = self.root / "recipe.json"
        for rid in ("E", "F"):
            spec["id"] = rid
            store.save(path, spec)
            recipe.run(self.root, path, [sys.executable, "-c", f"print({tap!r}, end='')"], 5)
        self.cli()
        for rid in ("E", "F"):
            cases = store.read(self.site / "runs" / rid / "results.json")["cases"]
            unresolved = {cid: row for cid, row in cases.items() if "observed_run" in row}
            self.assertEqual(len(unresolved), 2)
            page = (self.site / f"run-{rid}.html").read_text()
            before, separator, section = page.partition('<section class="unresolved">')
            self.assertTrue(separator)
            self.assertNotIn("Unresolved observation (", before)
            self.assertIn('class="SKIP">SKIP</i>', section)
            self.assertIn('class="PASS">PASS</i>', section)
            self.assertIn("required feature unavailable &lt;tag&gt;", section)
            self.assertNotIn("UNOBSERVED", section)
            pair = store.read(self.site / "diffs" / "A" / rid / "diff.json")
            self.assertEqual(set(pair["unpaired"][rid]), set(unresolved))
            self.assertFalse(set(unresolved) & {row["case_id"] for row in pair["changes"]})
            for cid, row in unresolved.items():
                self.assertEqual((row["observed_run"], row["identity_issue"]), (rid, "missing_name"))
                self.assertEqual(row["path"], [])
                self.assertIn(f'id="obs-{key(cid)}"', section)
                self.assertFalse((self.site / f"case-{key(cid)}.html").exists())
                obs = row["observations"][0]
                line = obs["evidence"]["end"]
                self.assertIn(f'href="evidence/{rid}/lines/1.html#L{line}"', section)
            for name in ("tests.html", f"collection-{key('mm')}.html", f"case-{key('mm:map')}.html"):
                text = (self.site / name).read_text()
                self.assertIn('<section class="unresolved">', text)
                self.assertIn(f'href="run-{rid}.html#obs-', text)
                self.assertNotIn("!unknown", text)

    def test_english_report_and_colored_collection_numbers(self):
        self.cli("C")
        overview = store.read(self.site / "overview.json")
        self.assertEqual(overview["trend"], ["A", "B", "C", "D"])
        self.assertEqual(overview["fixed_baseline"]["trend"], ["C"])
        page = (self.site / "index.html").read_text()
        collections = page.split("Collections in the latest complete full run", 1)[1].split("</table>", 1)[0]
        self.assertIn('<th>PASS</th><th>FAIL</th><th>SKIP</th>', collections)
        self.assertIn('<td><i class="PASS">1</i></td><td><i class="FAIL">0</i></td><td><i class="SKIP">1</i></td>', collections)
        self.assertIn("Full runs cover the installed KernelCI registry", page)
        for name in ("index.html", "runs.html", "tests.html", "run-C.html", "evidence/C/lines/1.html"):
            text = (self.site / name).read_text()
            self.assertIn('<html lang="en">', text)
            self.assertNotRegex(text, r"[\u3400-\u9fff]")
        source = self.root / "runs/C/manifest.json"
        manifest = self.site / "evidence/C/manifest.txt"
        self.assertEqual(source.read_bytes(), manifest.read_bytes())
        self.assertIn("安装清单", manifest.read_text())

    def test_verify_published_report(self):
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


class OptionalBaselineTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.site = self.root / "site"
        (self.root / "config.txt").write_text("CONFIG_FIXTURE=y\n")
        (self.root / "asset").write_text("fixture asset")
        (self.root / "inventory").write_text("mm:a\nriscv:b\nunused:c\n")

    def capture(self, rid, scope, tap, *, base=None):
        from ksledger import recipe

        path = self.root / "recipe.json"
        store.save(path, {
            "id": rid, "version": "fixture-1", "platform": "synthetic", "profile": "default",
            "scope": scope, "compare_to": base, "parent_run_id": base,
            "env": {"kernel": "fixture", "tests": "fixture", "ramdisk": "fixture", "toolchain": "fixture"},
            "paths": {
                "kernel": "asset", "tests": "asset", "ramdisk": "asset",
                "config": "config.txt", "inventory": "inventory",
            },
            "change": {"kind": "retest", "title": rid, "what": "Replay", "why": "Observe verdicts"},
        })
        return recipe.run(self.root, path, [sys.executable, "-c", f"print({tap!r}, end='')"], 5)

    def export(self):
        from runpy import run_path

        path = Path(__file__).resolve().parents[1] / "experiments/rv64-6af40ed0/export.py"
        run_path(str(path))["render"](self.root)
        return (self.root / "SUMMARY.md").read_text(), (self.root / "ENTRIES.md").read_text()

    def test_empty_archive_is_rejected_before_rendering(self):
        from ksledger import campaign

        with self.assertRaisesRegex(ValueError, "no runs"):
            campaign.build(self.root, self.site)
        self.assertFalse(self.site.exists())

    def test_disjoint_targeted_attempts_keep_individual_denominators_and_latest_snapshot(self):
        from ksledger import report

        self.capture("B01", "mm:a", "1..1\n# selftests: mm: a\n# 1..1\n# ok 1 alpha\n"
                     "ok 1 selftests: mm: a\n# KSELFTEST-DONE\n")
        self.capture("B02", "riscv:b", "1..1\nok 1 selftests: riscv: b\n# KSELFTEST-DONE\n", base="B01")
        data = report.build(self.root, self.site)
        o = store.read(self.site / "overview.json")
        self.assertIsNone(o["fixed_baseline"])
        self.assertIsNone(o["latest_complete_full"])
        self.assertEqual((o["latest_attempt"], o["collection_run"], data["current"]), ("B02", "B02", "B02"))
        self.assertEqual(o["trend"], ["B01", "B02"])
        self.assertEqual([
            (p["counts"], p["denominator"], p["installed"], p["pass_rate"])
            for p in o["runs"].values()
        ], [({"PASS": 1}, 1, 3, 100.0), ({"PASS": 1}, 1, 3, 100.0)])
        self.assertEqual(o["collections"], {
            "riscv": {"run_id": "B02", "ids": ["riscv:b"], "counts": {"PASS": 1}},
        })
        self.assertEqual([r["id"] for r in data["runs"]], ["B01", "B02"])
        self.assertEqual(data["runs"][0]["entries"]["mm:a"]["subs"][0]["path"], ["alpha"])
        self.assertEqual(store.read(self.site / "ledger.json")["current"], "B02")
        pair = store.read(self.site / "diffs/B01/B02/diff.json")
        self.assertEqual({r["case_id"] for r in pair["changes"]}, {"mm:a", "mm:a/alpha", "riscv:b"})
        self.assertTrue(all(r["kind"] == "scope" and not r["comparable"] for r in pair["changes"]))
        page = (self.site / "index.html").read_text()
        self.assertIn("Collections in the latest attempt", page)
        self.assertIn("Targeted only · riscv:b · Complete", page)
        self.assertIn("do not establish full-suite improvement", page)
        self.assertNotIn("percentage points", page)
        chart = (self.site / "trend.svg").read_text()
        for rid in ("B01", "B02"):
            self.assertIn(f"{rid} · fixture-1 · Targeted · Complete · 1/1", chart)
        first = (self.site / f"case-{report.key('mm:a/alpha')}.html").read_text()
        latest = first.split('<section class="latest">', 1)[1].split("</section>", 1)[0]
        self.assertIn('href="run-B01.html"', latest)
        self.assertIn('href="evidence/B01/lines/1.html#L4"', latest)
        self.assertNotIn('href="evidence/B02/', latest)
        collection = (self.site / f"collection-{report.key('mm')}.html").read_text()
        self.assertIn("B02 (latest attempt) · Targeted only · riscv:b · Complete", collection)
        self.assertIn("OUT_OF_SCOPE", collection)
        self.assertIn(f'href="case-{report.key("riscv:b")}.html"', (self.site / "tests.html").read_text())
        self.assertEqual((self.site / "evidence/B02/serial.txt").read_text(),
                         "1..1\nok 1 selftests: riscv: b\n# KSELFTEST-DONE\n")
        summary, entries = self.export()
        self.assertEqual(summary.count("| fixture-1 | Targeted | Complete | 1 | 1 | 3 | 0 | 100.00% |"), 2)
        self.assertIn("| `riscv` | 1 | 0 | 0 | 0 | 0 |", summary)
        self.assertIn("| `riscv:b` | PASS |", entries)
        for name in ("mm:a", "unused:c"):
            self.assertNotIn(f"`{name}`", entries)
        self.assertNotIn("PASS change:", summary)
        self.assertNotIn("Fixed-baseline entry pairs", entries)

    def test_incomplete_full_attempt_still_renders_named_outcomes_and_missing_coverage(self):
        from ksledger import report

        self.capture("I01", "full", "1..3\n# selftests: mm: a\n# 1..1\n# not ok 1 alpha\n"
                     "not ok 1 selftests: mm: a # TIMEOUT 5s\n")
        data = report.build(self.root, self.site)
        o = store.read(self.site / "overview.json")
        self.assertIsNone(o["fixed_baseline"])
        self.assertIsNone(o["latest_complete_full"])
        self.assertEqual((o["collection_run"], data["current"]), ("I01", "I01"))
        self.assertEqual(o["runs"]["I01"]["counts"], {"TIMEOUT": 1, "UNOBSERVED": 2})
        self.assertEqual((o["runs"]["I01"]["denominator"], o["runs"]["I01"]["pass_rate"]), (3, 0.0))
        self.assertEqual(o["collections"]["mm"]["counts"], {"TIMEOUT": 1})
        self.assertEqual(o["collections"]["riscv"]["counts"], {"UNOBSERVED": 1})
        page = (self.site / "index.html").read_text()
        self.assertIn("Collections in the latest attempt", page)
        self.assertIn("Full · Incomplete", page)
        self.assertNotIn("latest complete full run", page)
        self.assertIn("I01 · fixture-1 · Full · Incomplete · 0/3", (self.site / "trend.svg").read_text())
        self.assertIn("Incomplete evidence", (self.site / "run-I01.html").read_text())
        child = (self.site / f"case-{report.key('mm:a/alpha')}.html").read_text()
        self.assertIn('<td>Case verdict</td><td><i class="PASS">0</i></td><td><i class="FAIL">1</i>', child)
        self.assertIn('href="evidence/I01/lines/1.html#L4"', child)
        summary, entries = self.export()
        self.assertIn("| fixture-1 | Full | Incomplete | 0 | 3 | 3 | 2 | 0.00% |", summary)
        self.assertIn("| `mm` | 0 | 0 | 0 | 1 | 0 | 0 |", summary)
        self.assertIn("| `riscv:b` | UNOBSERVED |", entries)
        self.assertIn("| `mm:a` | TIMEOUT |", entries)
        self.assertNotIn("latest complete full run", summary)
        self.assertNotIn("PASS change:", summary)
        self.assertNotIn("Fixed-baseline entry pairs", entries)

    def test_first_eligible_full_run_is_selected_after_targeted_and_incomplete_attempts(self):
        from ksledger import campaign, report

        full = ("1..3\nok 1 selftests: mm: a\nnot ok 2 selftests: riscv: b # exit 1\n"
                "ok 3 selftests: unused: c # SKIP unsupported\n# KSELFTEST-DONE\n")
        self.capture("B01", "mm:a", "1..1\nok 1 selftests: mm: a\n# KSELFTEST-DONE\n")
        self.capture("I02", "full", "1..3\nok 1 selftests: mm: a\n")
        self.capture("ambiguous", "full", full.replace("1..3\n", "1..3\nok 1 selftests: mm: a\n"))
        self.capture("F03", "full", full)
        self.capture("F04", "full", full.replace("not ok", "ok").replace(" # exit 1", ""), base="F03")
        self.capture("B05", "mm:a", "1..1\nok 1 selftests: mm: a # SKIP unavailable\n# KSELFTEST-DONE\n", base="F04")
        report.build(self.root, self.site)
        o = store.read(self.site / "overview.json")
        self.assertEqual((o["latest_attempt"], o["latest_complete_full"], o["collection_run"]), ("B05", "F04", "F04"))
        audit = o["fixed_baseline"]
        self.assertEqual((audit["baseline"], audit["latest_comparable"], audit["trend"]), ("F03", "F04", ["F03", "F04"]))
        self.assertEqual(audit["delta_pp"], 33.33)
        self.assertEqual(o["runs"]["ambiguous"]["counts"], {"AMBIGUOUS": 1, "FAIL": 1, "SKIP": 1})
        self.assertIn("before_baseline", audit["runs"]["I02"]["excluded"])
        self.assertEqual(o["collections"]["mm"]["counts"], {"PASS": 1})
        for baseline in ("missing", "B01", "I02", "ambiguous"):
            with self.subTest(baseline=baseline), self.assertRaisesRegex(ValueError, "baseline"):
                campaign.build(self.root, self.root / "invalid", baseline=baseline)
        self.assertFalse((self.root / "invalid").exists())
        override = self.root / "override"
        data = campaign.build(self.root, override, baseline="F04")
        audit = store.read(override / "overview.json")["fixed_baseline"]
        self.assertEqual((audit["baseline"], audit["trend"], audit["delta_pp"]), ("F04", ["F04"], 0.0))
        self.assertEqual((data["current"], data["baseline"]), ("F04", "F04"))

    def test_latest_incomplete_targeted_case_never_reuses_an_earlier_pass(self):
        from ksledger import report

        self.capture("B01", "mm:a", "1..1\n# selftests: mm: a\n# 1..1\n# ok 1 alpha\n"
                     "ok 1 selftests: mm: a\n# KSELFTEST-DONE\n")
        self.capture("B02", "mm:a", "1..1\n# selftests: mm: a\n# 1..1\n# not ok 1 alpha\n", base="B01")
        report.build(self.root, self.site)
        o = store.read(self.site / "overview.json")
        self.assertIsNone(o["fixed_baseline"])
        self.assertEqual(o["collections"], {
            "mm": {"run_id": "B02", "ids": ["mm:a"], "counts": {"UNOBSERVED": 1}},
        })
        self.assertIsNone(o["runs"]["B02"]["pass_rate"])
        self.assertIn("Targeted only · mm:a · Incomplete", (self.site / "index.html").read_text())
        for cid, expected in (("mm:a", "No usable verdict for this case"), ("mm:a/alpha", '<i class="FAIL">1</i>')):
            page = (self.site / f"case-{report.key(cid)}.html").read_text()
            latest = page.split('<section class="latest">', 1)[1].split("</section>", 1)[0]
            self.assertIn('href="run-B02.html"', latest)
            self.assertIn("Incomplete evidence", latest)
            self.assertIn(expected, latest)
            self.assertIn('href="evidence/B02/', latest)
            self.assertNotIn('href="evidence/B01/', latest)

    def test_latest_full_inventory_snapshot_is_separate_from_fixed_baseline(self):
        from ksledger import report

        full = ("1..3\nok 1 selftests: mm: a\nnot ok 2 selftests: riscv: b # exit 1\n"
                "ok 3 selftests: unused: c # SKIP unsupported\n# KSELFTEST-DONE\n")
        self.capture("F01", "full", full)
        (self.root / "inventory").write_text("mm:a\nriscv:b\nunused:c\nextra:d\n")
        expanded = (full.replace("1..3", "1..4").replace("not ok", "ok").replace(" # exit 1", "")
                    .replace("# KSELFTEST-DONE", "not ok 4 selftests: extra: d # TIMEOUT 5s\n# KSELFTEST-DONE"))
        self.capture("F02", "full", expanded, base="F01")
        data = report.build(self.root, self.site)
        o = store.read(self.site / "overview.json")
        self.assertEqual((o["latest_complete_full"], o["collection_run"], data["current"]), ("F02", "F02", "F02"))
        self.assertEqual((o["runs"]["F01"]["denominator"], o["runs"]["F02"]["denominator"]), (3, 4))
        self.assertEqual(o["runs"]["F02"]["pass_rate"], 50.0)
        self.assertEqual(o["collections"]["extra"], {"run_id": "F02", "ids": ["extra:d"], "counts": {"TIMEOUT": 1}})
        self.assertEqual(o["collections"]["riscv"]["counts"], {"PASS": 1})
        audit = o["fixed_baseline"]
        self.assertEqual((audit["baseline"], audit["latest_comparable"], audit["denominator"]), ("F01", "F01", 3))
        self.assertEqual(audit["runs"]["F02"]["excluded"], ["inventory_changed"])
        self.assertEqual(audit["delta_pp"], 0.0)
        collection = (self.site / f"collection-{report.key('extra')}.html").read_text()
        self.assertIn("F02 (latest complete full run) · Full · Complete", collection)
        self.assertIn('<i class="TIMEOUT">TIMEOUT</i>', collection)
        summary, entries = self.export()
        self.assertIn("| fixture-1 | Full | Complete | 2 | 4 | 4 | 0 | 50.00% |", summary)
        self.assertIn("| `extra` | 0 | 0 | 0 | 1 | 0 |", summary)
        snapshot, separator, fixed = entries.partition("## Fixed-baseline entry pairs")
        self.assertTrue(separator)
        self.assertIn("| `extra:d` | TIMEOUT |", snapshot)
        self.assertNotIn("`extra:d`", fixed)
        self.assertIn("| `riscv:b` | FAIL |", fixed)
