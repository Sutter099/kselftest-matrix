"""Audit metadata for decoded serial evidence, opt-in only."""

import unittest

from ksledger.serial import parse


def entry(*body, detailed=True):
    lines = ["1..1", "# selftests: mm: a", *body, "ok 1 - mm/a"]
    return parse(iter(lines), ["mm:a"], detailed=detailed)["entries"]["mm:a"]


class DetailTests(unittest.TestCase):
    def test_nested_paths_are_not_split_from_display_names(self):
        body = [
            "# 1..2",
            "#     KTAP version 1",
            "#     1..1",
            "#         1..1",
            "#         ok 1 - leaf #1",
            "#     not ok 1 - inner # TODO known",
            "# ok 1 - outer",
            "# ok 2 - outer / inner / leaf #1",
        ]
        row = entry(*body)
        nested, flat = row["subs"]
        self.assertEqual(nested["path"], ["outer", "inner", "leaf #1"])
        self.assertEqual((nested["start"], nested["line"]), (7, 7))
        self.assertEqual(flat["path"], [nested["name"]])
        self.assertEqual(row["flags"], [])
        self.assertEqual(
            [(p["path"], p["status"], p["start"], p["line"]) for p in row["parents"]],
            [(["outer", "inner"], "XFAIL", 6, 8), (["outer"], "PASS", 4, 9)],
        )
        legacy = entry(*body, detailed=False)
        self.assertIn("ambiguous_subtests", legacy["flags"])
        self.assertNotIn("parents", legacy)
        self.assertNotIn("path", legacy["subs"][0])

    def test_standard_ktap_paths_keep_multiple_levels(self):
        body = (
            "# KTAP version 1",
            "# 1..2",
            "#   KTAP version 1",
            "#   1..1",
            "#     KTAP version 1",
            "#     1..1",
            "#     ok 1 leaf",
            "#   ok 1 inner",
            "# ok 1 outer",
            "# ok 2 direct",
        )
        row = entry(*body)
        self.assertEqual(row["flags"], [])
        self.assertEqual(
            [(s["path"], s["line"]) for s in row["subs"]],
            [(["outer", "inner", "leaf"], 9), (["direct"], 12)],
        )
        self.assertEqual(
            [(p["path"], p["start"], p["line"]) for p in row["parents"]],
            [(["outer", "inner"], 7, 10), (["outer"], 5, 11)],
        )
        legacy = entry(*body, detailed=False)
        self.assertEqual([s["name"] for s in legacy["subs"]], ["inner / leaf", "outer", "direct"])

    def test_wrapped_child_keeps_verdicts_beyond_its_inner_plan(self):
        row = entry(
            "# TAP version 13",
            "# 1..1",
            "# # KTAP version 1",
            "# # 1..1",
            "# # ok 1 check #1",
            "# # not ok 2 check #2 # TIMEOUT 25 seconds",
            "# not ok 1 wrapper",
        )
        self.assertEqual(
            [(s["path"], s["status"], s["line"]) for s in row["subs"]],
            [
                (["wrapper", "check #1"], "PASS", 7),
                (["wrapper", "check #2"], "TIMEOUT", 8),
            ],
        )
        self.assertIn("line 6: inner plan 1, saw 2 results", row["warnings"])
        self.assertEqual(row["parents"][0]["path"], ["wrapper"])

    def test_empty_nested_wrappers_are_parents_without_leaves(self):
        row = entry(
            "# 1..2",
            "# # 1..1",
            "# # # KTAP version 1",
            "# # # 1..0 # SKIP unavailable",
            "# # ok 1 empty # SKIP unavailable",
            "# ok 1 outer",
            "# ok 2 direct",
        )
        self.assertEqual(row["flags"], ["hidden_skip"])
        self.assertEqual([s["path"] for s in row["subs"]], [["direct"]])
        self.assertEqual(
            [(p["path"], p["status"], p["start"], p["line"]) for p in row["parents"]],
            [(["outer", "empty"], "SKIP", 5, 7), (["outer"], "PASS", 4, 8)],
        )

    def test_directives_do_not_supply_a_missing_identity(self):
        row = entry(
            "# 1..4",
            "# ok 1 # SKIP Vector not supported",
            "# not ok 2",
            "# ok 3 -",
            "# not ok 4 - real # UNRESOLVED why",
        )
        skip, bare, dash, named = row["subs"]
        self.assertEqual((skip["status"], skip["reason"]), ("SKIP", "SKIP Vector not supported"))
        for verdict in (skip, bare, dash):
            self.assertTrue(verdict["ambiguous"])
            self.assertTrue(verdict["unresolved_path"])
            self.assertEqual((verdict["name"], verdict["path"]), ("", []))
        self.assertEqual((named["raw"], named["reason"]), ("not ok", "UNRESOLVED why"))
        self.assertFalse(named.get("ambiguous"))
        self.assertEqual(named["path"], ["real"])

    def test_unnamed_nested_verdict_does_not_shadow_its_parent(self):
        from ksledger import campaign

        row = entry("# 1..1", "# # 1..1", "# # ok 1 # SKIP unavailable", "# ok 1 wrapper")
        run = {
            "id": "A",
            "installed": ["mm:a"],
            "planned": ["mm:a"],
            "entries": {"mm:a": row},
            "base": None,
            "complete": True,
            "issues": [],
            "actual_serial_sha256": "",
        }
        cases = campaign.results(run, {})["cases"]
        assert isinstance(cases, dict)
        self.assertEqual(cases["mm:a/wrapper"]["status"], "PASS")
        self.assertEqual(cases["mm:a/wrapper"]["level"], "parent")
        child = cases["mm:a/!unknown/A/5"]
        self.assertEqual(child["status"], "AMBIGUOUS")
        self.assertEqual(child["observations"][0]["status"], "SKIP")

    def test_unresolved_parent_never_turns_a_leaf_into_a_direct_test(self):
        for tail in ([], ["# 1..1"], ["# ok X suite"], ["# ok 1 # SKIP disabled"]):
            with self.subTest(tail=tail):
                row = entry("# # 1..1", "# # ok 1 x", *tail)
                self.assertTrue(row["subs"][0].get("ambiguous"))
                self.assertTrue(row["subs"][0].get("unresolved_path"))
                self.assertIn("ambiguous_subtests", row["flags"])
                self.assertEqual(row["subs"][0]["path"], ["x"])
        row = entry("# 1..1", "# # # 1..1", "# # # ok 1 x", "# ok 1 wrapper")
        self.assertTrue(row["subs"][0]["ambiguous"])
        self.assertTrue(row["subs"][0]["unresolved_path"])
        self.assertFalse(row["parents"][0].get("unresolved_path"))

    def test_duplicate_paths_retain_each_verdict_but_cannot_pair(self):
        row = entry("# 1..3", "# ok 1 one", "# not ok 2 one", "# ok 3 two")
        self.assertEqual([s["line"] for s in row["subs"]], [4, 5, 6])
        self.assertEqual([s.get("ambiguous", False) for s in row["subs"]], [True, True, False])
        self.assertFalse(any(s.get("unresolved_path") for s in row["subs"]))

    def test_repeated_parent_paths_block_every_descendant(self):
        row = entry(
            "# 1..3",
            "# # 1..1",
            "# # # 1..1",
            "# # # ok 1 a",
            "# # ok 1 inner",
            "# ok 1 wrapper",
            "# # 1..1",
            "# # ok 1 b",
            "# not ok 2 wrapper",
            "# ok 3 direct",
        )
        self.assertEqual(
            [p["path"] for p in row["parents"]],
            [["wrapper", "inner"], ["wrapper"], ["wrapper"]],
        )
        self.assertTrue(all(p["ambiguous"] for p in row["parents"]))
        a, b, direct = row["subs"]
        self.assertEqual([a["path"], b["path"]], [["wrapper", "inner", "a"], ["wrapper", "b"]])
        self.assertTrue(a["ambiguous"])
        self.assertTrue(b["ambiguous"])
        self.assertFalse(direct.get("ambiguous"))
        self.assertFalse(any(s.get("unresolved_path") for s in (*row["parents"], a, b, direct)))

    def test_top_duplicates_do_not_elect_a_winner(self):
        lines = ["1..3", "ok 1 - mm/a", "not ok 2 - a # exit 1", "ok 3 - mm:a"]
        report = parse(lines, ["mm:a"], detailed=True)
        row = report["entries"]["mm:a"]
        self.assertIn("ambiguous_top", row["flags"])
        self.assertEqual(row["ambiguous_top"], [2, 3, 4])
        self.assertEqual((row["status"], row["line"], row["reason"]), ("NO_RESULT", None, ""))
        self.assertEqual(
            [(v["line"], v["raw"], v["status"], v["reason"]) for v in row["verdicts"]],
            [
                (2, "ok", "PASS", ""),
                (3, "not ok", "FAIL", "exit 1"),
                (4, "ok", "PASS", ""),
            ],
        )
        self.assertNotIn("missing verdict", " ".join(report["issues"]))
        self.assertEqual(parse(lines, ["mm:a"])["entries"]["mm:a"]["status"], "PASS")

    def test_inner_integrity_warnings_reference_the_broken_evidence(self):
        row = entry("# TAP version 13", "# 1..3", "# ok 2 x", "# not ok bad", "# Bail out!")
        warnings = "\n".join(row["warnings"])
        for warning in (
            "line 4: inner plan 3, saw 1",
            "line 5: inner number 2",
            "line 6: malformed inner TAP",
            "line 7: Bail out!",
        ):
            self.assertIn(warning, warnings)
        self.assertEqual(row["status"], "PASS")
        self.assertFalse(row["subs"][0].get("ambiguous"))
        self.assertIn("malformed_inner_plan", row["flags"])
        report = parse(
            ["1..1", "# selftests: mm: a", "# 1..2", "# ok 1 x"],
            ["mm:a"],
            detailed=True,
        )
        self.assertIn("line 2: missing verdict", " ".join(report["issues"]))
        self.assertIn("line 3: inner plan 2", report["entries"]["mm:a"]["warnings"][0])

    def test_loss_and_restart_do_not_silently_reparent_an_earlier_block(self):
        for boundary in ("# # TAP version 13", "# [5 lines omitted]"):
            with self.subTest(boundary=boundary):
                row = entry(
                    "# 1..1",
                    "# # 1..1",
                    "# # ok 1 x",
                    boundary,
                    "# # 1..1",
                    "# # ok 1 y",
                    "# ok 1 wrapper",
                )
                old, new = row["subs"]
                self.assertTrue(old.get("ambiguous"))
                self.assertTrue(old.get("unresolved_path"))
                self.assertFalse(new.get("ambiguous"))
                self.assertEqual(new["path"], ["wrapper", "y"])
                self.assertIn("line 6:", " ".join(row["warnings"]))
        cut = entry("# 1..1", "# ok 1 name [truncated]")
        self.assertTrue(cut["subs"][0]["ambiguous"])
        self.assertTrue(cut["subs"][0]["unresolved_path"])
