"""Offline raw serial fixtures for the kselftest stdio runner."""

import unittest

from ksledger.serial import parse


class SerialTests(unittest.TestCase):
    def test_runner_evidence(self):
        lines = iter(
            [
                "boot\n",
                "[    0.3] ok 1 - mm/foo.sh",
                "TAP version 13\r\n",
                "1..2\r\n",
                "\033[1m# selftests: mm: foo.sh\033[0m\r\n",
                "# timeout set to 45",
                "ok 1 selftests: mm: foo.sh\r\n",
                "# selftests: net/ovpn: test.sh",
                "not ok 2 - selftests: net/ovpn: test.sh # exit=1",
            ]
        )
        report = parse(lines, ["mm:foo.sh", "net/ovpn:test.sh"])
        self.assertEqual(
            report,
            {
                "issues": [],
                "entries": {
                    "mm:foo.sh": {
                        "status": "PASS",
                        "start": 5,
                        "line": 7,
                        "reason": "",
                        "subs": [],
                        "flags": [],
                    },
                    "net/ovpn:test.sh": {
                        "status": "FAIL",
                        "start": 8,
                        "line": 9,
                        "reason": "exit=1",
                        "subs": [],
                        "flags": [],
                    },
                },
            },
        )

    def test_simple_directives(self):
        cases = [
            ("ok", "SKIP timeout 45s", "TIMEOUT"),
            ("not ok", "TIMEOUT", "TIMEOUT"),
            ("not ok", "exit=4", "SKIP"),
            ("not ok", "exit 4", "SKIP"),
            ("ok", "skip no swap", "SKIP"),
            ("not ok", "XFAIL known", "XFAIL"),
            ("ok", "XPASS", "XPASS"),
            ("not ok", "ERROR", "ERROR"),
            ("not ok", "TODO known", "XFAIL"),
            ("ok", "TODO known", "XPASS"),
            ("not ok", "exit=40", "FAIL"),
            ("ok", "", "PASS"),
        ]
        for kind, reason, expected in cases:
            with self.subTest(reason=reason, kind=kind):
                verdict = f"{kind} 1 - mm/timeout.sh" + (f" # {reason}" if reason else "")
                report = parse(["1..1", verdict], ["mm:timeout.sh"])
                self.assertEqual(report["issues"], [])
                row = report["entries"]["mm:timeout.sh"]
                self.assertEqual(
                    (row["status"], row["reason"], row["start"]), (expected, reason, None)
                )

    def test_reject_ambiguous_or_extra_names(self):
        planned = ["net:ovpn/test.sh", "net/ovpn:test.sh"]
        for label, problem in [
            ("net/ovpn/test.sh", "ambiguous"),
            ("test.sh", "ambiguous"),
            ("selftests: other: test.sh", "unplanned"),
            ("other/test.sh", "unplanned"),
        ]:
            with self.subTest(label=label):
                report = parse(
                    ["1..2", f"ok 1 - {label}", "ok 2 selftests: net/ovpn: test.sh"], planned
                )
                self.assertIn(problem, " ".join(report["issues"]))
                self.assertEqual(list(report["entries"]), planned)
                self.assertEqual(report["entries"][planned[0]]["status"], "NOT_STARTED")
                self.assertEqual(report["entries"][planned[1]]["line"], 3)

    def test_interrupted_entry_is_distinct_from_never_started(self):
        report = parse(
            ["1..3", "# selftests: mm: a", "ok 1 - mm/a", "# selftests: mm: b", "[ 3.1] panic"],
            ["mm:a", "mm:b", "mm:c"],
        )
        a, b, c = report["entries"].values()
        self.assertEqual(
            [a["status"], b["status"], c["status"]], ["PASS", "NO_RESULT", "NOT_STARTED"]
        )
        self.assertEqual((b["start"], b["line"], c["start"]), (4, None, None))
        for name in ["mm:b", "mm:c"]:
            self.assertIn(name, " ".join(report["issues"]))

    def test_duplicate_evidence_does_not_replace_the_first_run(self):
        report = parse(
            [
                "1..2",
                "# selftests: mm: a",
                "not ok 1 selftests: mm: a",
                "# selftests: mm: a",
                "ok 2 selftests: mm: a",
            ],
            ["mm:a", "mm:a"],
        )
        for problem in ("duplicate planned", "duplicate start", "duplicate verdict"):
            self.assertIn(problem, " ".join(report["issues"]))
        first = report["entries"]["mm:a"]
        self.assertEqual((first["status"], first["start"], first["line"]), ("FAIL", 2, 3))
        self.assertIn("ambiguous_top", first["flags"])

    def test_plan_integrity_even_with_all_entries_present(self):
        a, b = "ok 1 - mm/a", "ok 2 - mm/b"
        for lines, problem in [
            ([a, b], "missing top"),
            (["1..3", a, b], "plan"),
            (["1..1", a, b], "plan"),
            (["1..2", "1..2", a, b], "duplicate"),
            (["1..2", a, "ok 1 - mm/b"], "number"),
            (["1..2", b, a], "number"),
            (["1..2", "ok 1 - mm/b", "ok 2 - mm/a"], "order"),
        ]:
            with self.subTest(lines=lines):
                report = parse(lines, ["mm:a", "mm:b"])
                self.assertIn(problem, " ".join(report["issues"]))
                self.assertEqual(
                    [r["status"] for r in report["entries"].values()], ["PASS", "PASS"]
                )

    def test_separate_tap_headers_restart_plan_and_numbering(self):
        run = [
            "TAP version 13",
            "1..1",
            "ok 1 selftests: mm: a",
            "[ 31.2] noise",
            "TAP version 13",
            "1..1",
            "ok 1 selftests: net: b",
        ]
        planned = ["mm:a", "net:b"]
        self.assertEqual(parse(run, planned)["issues"], [])
        for i in [1, 4, 5]:
            self.assertTrue(parse(run[:i] + run[i + 1 :], planned)["issues"])
        run[1], run[5] = "1..2", "1..0"
        self.assertIn("plan", " ".join(parse(run, planned)["issues"]))

    def test_loss_markers_and_malformed_lines_invalidate_even_a_complete_plan(self):
        for problem in [
            "# ... [347 lines omitted] ...",
            "[output truncated]",
            "Bail out!",
            "not ok X selftests: mm: a",
            "ok 2",
            "1..x",
            "# selftests: mm:",
            "ok " + "7" * 5000 + " - mm/a",
            "TAP version x",
        ]:
            with self.subTest(problem=problem[:50]):
                report = parse(["1..1", problem, "ok 1 - mm/a"], ["mm:a"])
                self.assertIn("line 2", " ".join(report["issues"]))
                self.assertEqual(report["entries"]["mm:a"]["status"], "PASS")

    def test_preserve_nested_leaves_and_parameters_in_source_order(self):
        report = parse(
            [
                "1..1",
                "# selftests: mm: ksft_cow.sh",
                "# TAP version 13",
                "# # running ./cow",
                "# # TAP version 13",
                "# # 1..2",
                "# # ok 1 - map [size=4 KiB]",
                "# # # [RUN] read",
                "# # not ok 2 read (size=64 KiB) # XFAIL kernel issue",
                "# ok 1 cow --fork",
                "# ok 2 - standalone",
                "# 1..2",
                "ok 1 selftests: mm: ksft_cow.sh",
            ],
            ["mm:ksft_cow.sh"],
        )
        row = report["entries"]["mm:ksft_cow.sh"]
        self.assertEqual(
            row["subs"],
            [
                {
                    "name": "cow --fork / map [size=4 KiB]",
                    "status": "PASS",
                    "line": 7,
                    "reason": "",
                },
                {
                    "name": "cow --fork / read (size=64 KiB)",
                    "status": "XFAIL",
                    "line": 9,
                    "reason": "XFAIL kernel issue",
                },
                {"name": "standalone", "status": "PASS", "line": 11, "reason": ""},
            ],
        )
        self.assertEqual((report["issues"], row["flags"]), ([], []))

    def test_linux_directive_first_result_and_skip_only_diagnostics(self):
        report = parse(
            [
                "1..1",
                "# selftests: mm: a",
                "# TAP version 13",
                "# 1..2",
                "# # 1..2",
                "# # ok 1 # SKIP COW (swapped out)",
                "# # not ok 2 # XFAIL COW (huge page)",
                "# ok 1 cow",
                "# # 1..0 # SKIP no THP",
                "# ok 2 thp # SKIP",
                "# # SKIP ./unavailable",
                "ok 1 selftests: mm: a",
            ],
            ["mm:a"],
        )
        row = report["entries"]["mm:a"]
        self.assertEqual(
            [(s["name"], s["status"]) for s in row["subs"]],
            [
                ("cow / COW (swapped out)", "SKIP"),
                ("cow / COW (huge page)", "XFAIL"),
                ("thp", "SKIP"),
            ],
        )
        self.assertEqual(row["status"], "PASS")
        self.assertIn("hidden_skip", row["flags"])
        self.assertEqual(report["issues"], [])

    def test_hidden_coverage_does_not_override_runner_or_create_leaves(self):
        for detail, flag in [
            ("# 1..0 # SKIP missing root", "hidden_skip"),
            ("# # SKIP ./helper", "hidden_skip"),
            ("# # [SKIP] feature", "hidden_skip"),
            ("# 1..0", "empty"),
            ("# # Totals: pass:0 fail:0 xfail:0 xpass:0 skip:0 error:0", "empty"),
            ("# # Totals: pass:0 fail:0 xfail:0 xpass:0 skip:1 error:0", "hidden_skip"),
        ]:
            with self.subTest(detail=detail):
                report = parse(
                    ["1..1", "# selftests: mm: a", detail, "not ok 1 selftests: mm: a # exit=1"],
                    ["mm:a"],
                )
                row = report["entries"]["mm:a"]
                self.assertIn(flag, row["flags"])
                self.assertEqual((row["status"], row["subs"]), ("FAIL", []))

    def test_inner_integrity_only_flags_the_affected_entry(self):
        for bad in [
            ["# 1..2", "# ok 1 x"],
            ["# 1..1", "# ok 2 x"],
            ["# 1..1", "# 1..1", "# ok 1 x"],
            ["# 1..bad"],
            ["# TAP version 13", "# ok 1 x"],
            ["# 1..1", "# ok 1"],
            ["# # 1..3", "# # ok 1 x", "# ok 1 suite", "# 1..1"],
            ["# 1..1", "# ok 1 # SKIP"],
            ["# 1..0", "# ok 1 x"],
        ]:
            with self.subTest(bad=bad):
                report = parse(
                    ["1..2", "# selftests: mm: a", *bad, "ok 1 selftests: mm: a", "ok 2 - mm/b"],
                    ["mm:a", "mm:b"],
                )
                a, b = report["entries"].values()
                self.assertIn("malformed_inner_plan", a["flags"])
                self.assertEqual((a["status"], b["flags"], report["issues"]), ("PASS", [], []))
                self.assertFalse(any(not sub["name"] for sub in a["subs"]))

    def test_duplicate_leaf_names_keep_every_observation(self):
        report = parse(
            [
                "1..1",
                "# selftests: mm: a",
                "# 1..2",
                "# ok 1 - read (4K)",
                "# not ok 2 - read (4K)",
                "ok 1 selftests: mm: a",
            ],
            ["mm:a"],
        )
        row = report["entries"]["mm:a"]
        self.assertIn("ambiguous_subtests", row["flags"])
        self.assertEqual(
            [(s["line"], s["status"]) for s in row["subs"]], [(4, "PASS"), (5, "FAIL")]
        )

    def test_mismatched_start_cannot_lend_children_to_a_different_verdict(self):
        report = parse(
            [
                "1..2",
                "# selftests: mm: b",
                "# 1..1",
                "# ok 1 x",
                "ok 1 - mm/a",
                "# ok 2 noise",
                "ok 2 - mm/b",
            ],
            ["mm:a", "mm:b"],
        )
        a, b = report["entries"].values()
        self.assertIn("mismatch", " ".join(report["issues"]))
        self.assertEqual(a["subs"], [])
        self.assertEqual([s["name"] for s in b["subs"]], ["x"])

    def test_restarting_and_truncating_keep_only_observed_children(self):
        report = parse(
            [
                "1..3",
                "# selftests: mm: a",
                "# 1..1",
                "# ok 1 - first",
                "# selftests: mm: b",
                "# 1..1",
                "# ok 1 - second",
                "ok 2 selftests: mm: b",
                "# selftests: mm: c",
                "# 1..2",
                "# ok 1 - third",
            ],
            ["mm:a", "mm:b", "mm:c"],
        )
        rows = list(report["entries"].values())
        self.assertEqual([row["status"] for row in rows], ["NO_RESULT", "PASS", "NO_RESULT"])
        self.assertEqual(
            [[s["name"] for s in row["subs"]] for row in rows], [["first"], ["second"], ["third"]]
        )
        self.assertIn("malformed_inner_plan", rows[2]["flags"])
        self.assertIn("interrupted", " ".join(report["issues"]))

    def test_repeated_nested_header_does_not_orphan_visible_prefix(self):
        report = parse(
            [
                "1..1",
                "# selftests: mm: a",
                "# TAP version 13",
                "# # TAP version 13",
                "# # 1..2",
                "# # ok 1 x",
                "# # TAP version 13",
                "# # 1..2",
                "# # ok 1 x",
                "# # ok 2 y",
                "# ok 1 suite",
                "# 1..1",
                "ok 1 - mm/a",
            ],
            ["mm:a"],
        )
        row = report["entries"]["mm:a"]
        self.assertEqual([s["name"] for s in row["subs"]], ["suite / x", "suite / x", "suite / y"])
        self.assertIn("ambiguous_subtests", row["flags"])
        self.assertIn("malformed_inner_plan", row["flags"])

    def test_bailout_after_all_inner_results_is_not_a_bad_plan(self):
        report = parse(
            [
                "1..1",
                "# selftests: mm: a",
                "# 1..1",
                "# not ok 1 x",
                "# Bail out! 1 out of 1 tests failed",
                "not ok 1 - mm/a # exit=1",
            ],
            ["mm:a"],
        )
        self.assertNotIn("malformed_inner_plan", report["entries"]["mm:a"]["flags"])
        self.assertEqual(report["entries"]["mm:a"]["subs"][0]["status"], "FAIL")

    def test_hash_parameters_are_part_of_the_leaf_identity(self):
        report = parse(
            [
                "1..1",
                "# selftests: mm: a",
                "# 1..2",
                "# ok 1 - address #1 [len=64]",
                "# ok 2 - address #2 [len=64] # SKIP no swap",
                "ok 1 - mm/a",
            ],
            ["mm:a"],
        )
        row = report["entries"]["mm:a"]
        self.assertEqual(
            [s["name"] for s in row["subs"]], ["address #1 [len=64]", "address #2 [len=64]"]
        )
        self.assertEqual(row["subs"][1]["status"], "SKIP")

    def test_indented_subtests_cannot_satisfy_the_top_plan(self):
        report = parse(["1..1", "# selftests: mm: a", "    1..1", "    ok 1 - mm/a"], ["mm:a"])
        self.assertEqual(report["entries"]["mm:a"]["status"], "NO_RESULT")
        self.assertTrue(report["issues"])

    def test_indented_ktap_below_the_runner_prefix(self):
        for indent, detailed in (("  ", True), ("    ", False)):
            with self.subTest(indent=indent, detailed=detailed):
                report = parse(
                    [
                        "TAP version 13",
                        "1..1",
                        "# selftests: mm: a",
                        "# KTAP version 1",
                        "# 1..1",
                        f"# {indent}KTAP version 1",
                        f"# {indent}1..1",
                        f"# {indent}ok 1 - check",
                        "# ok 1 - suite",
                        "ok 1 - mm/a",
                    ],
                    ["mm:a"],
                    detailed=detailed,
                )
                row = report["entries"]["mm:a"]
                self.assertEqual([s["name"] for s in row["subs"]], ["suite / check"])
                self.assertEqual(row["flags"], [])

    def test_midstream_plan_is_not_a_valid_trailing_plan(self):
        a, b = "ok 1 - mm/a", "ok 2 - mm/b"
        planned = ["mm:a", "mm:b"]
        self.assertTrue(parse([a, "1..2", b], planned)["issues"])
        self.assertEqual(parse([a, b, "1..2"], planned)["issues"], [])

    def test_extra_or_malformed_start_never_binds_to_a_known_basename(self):
        for start in ["# selftests: other: a", "#  selftests: other: a", "# selftests: a"]:
            with self.subTest(start=start):
                report = parse(["1..1", start, "# ok 1 - leaked", "ok 1 - mm/a"], ["mm:a"])
                self.assertTrue(report["issues"])
                self.assertEqual(report["entries"]["mm:a"]["subs"], [])

    def test_directive_first_diagnostic_needs_a_recognized_directive_and_name(self):
        report = parse(
            [
                "1..1",
                "# selftests: mm: a",
                "# 1..2",
                "# ok 1 # diagnostic only",
                "# ok 2 - # SKIP",
                "ok 1 - mm/a",
            ],
            ["mm:a"],
        )
        row = report["entries"]["mm:a"]
        self.assertEqual(row["subs"], [])
        self.assertIn("malformed_inner_plan", row["flags"])

    def test_unknown_context_cannot_be_resolved_by_basename_alone(self):
        report = parse(["1..1", "# selftests: other: a", "ok 1 - a"], ["mm:a"])
        self.assertIn("unplanned", " ".join(report["issues"]))
        self.assertEqual(report["entries"]["mm:a"]["status"], "NOT_STARTED")

    def test_legacy_duration_block_follows_its_simple_verdict(self):
        report = parse(
            [
                "TAP version 13",
                "ok 1 - acct/a",
                "#   duration 0s (budget 90s)",
                "#   TAP version 13",
                "#   1..1",
                "#   ok 1 Successfully logged.",
                "#   # Totals: pass:1 fail:0 xfail:0 xpass:0 skip:0 error:0",
                "not ok 2 - acct/b # exit 1",
                "#   duration 1s (budget 90s)",
                "#   1..0 # SKIP disabled",
                "1..2",
            ],
            ["acct:a", "acct:b"],
        )
        a, b = report["entries"].values()
        self.assertEqual(report["issues"], [])
        self.assertEqual(
            a["subs"], [{"name": "Successfully logged.", "status": "PASS", "reason": "", "line": 6}]
        )
        self.assertEqual(a["flags"], [])
        self.assertEqual((b["flags"], b["subs"], b["status"]), (["hidden_skip"], [], "FAIL"))

    def test_duration_prefix_is_not_a_ktap_level(self):
        report = parse(
            [
                "ok 1 - mm/a",
                "#   duration 0s",
                "#   KTAP version 1",
                "#   1..1",
                "#     KTAP version 1",
                "#     1..1",
                "#     ok 1 check",
                "#   ok 1 suite",
                "1..1",
            ],
            ["mm:a"],
            detailed=True,
        )
        row = report["entries"]["mm:a"]
        self.assertEqual(report["issues"], [])
        self.assertEqual(row["flags"], [])
        self.assertEqual([(s["path"], s["line"]) for s in row["subs"]], [(["suite", "check"], 7)])
        self.assertEqual(
            [(p["path"], p["start"], p["line"]) for p in row["parents"]], [(["suite"], 5, 8)]
        )

    def test_completion_marker_freezes_duration_results(self):
        for detailed in (False, True):
            with self.subTest(detailed=detailed):
                lines = [
                    "1..1",
                    "ok 1 - mm/a",
                    "#   duration 0s",
                    "#   KTAP version 1",
                    "#   1..1",
                    "#   ok 1 early",
                    "\033[32m__DONE__\033[0m\r\n",
                    "#   diagnostics only",
                ]
                report = parse(lines, ["mm:a"], done="__DONE__", detailed=detailed)
                self.assertEqual(report["issues"], [])
                late = lines + ["#   not ok 2 late", "not ok 2 - mm/a"]
                report = parse(late, ["mm:a"], done="__DONE__", detailed=detailed)
                self.assertEqual(
                    report["issues"],
                    ["line 9: TAP after completion marker", "line 10: TAP after completion marker"],
                )
                row = report["entries"]["mm:a"]
                self.assertEqual((row["status"], row["line"], row["flags"]), ("PASS", 2, []))
                self.assertEqual([(s["name"], s["line"]) for s in row["subs"]], [("early", 6)])

    def test_completion_marker_does_not_allow_a_late_duration_to_start(self):
        report = parse(
            [
                "1..1",
                "ok 1 - mm/a",
                "__DONE__",
                "#   duration 0s",
                "#   1..1",
                "#   ok 1 late",
            ],
            ["mm:a"],
            done="__DONE__",
        )
        self.assertEqual(report["issues"], ["line 6: TAP after completion marker"])
        self.assertEqual(report["entries"]["mm:a"]["subs"], [])

    def test_completion_marker_leaves_started_entry_without_verdict(self):
        report = parse(
            [
                "1..1",
                "# selftests: mm: a",
                "# KTAP version 1",
                "# 1..1",
                "#   KTAP version 1",
                "#   1..1",
                "#   ok 1 early",
                "__DONE__",
                "# ok 1 late parent",
                "ok 1 - mm/a",
            ],
            ["mm:a"],
            detailed=True,
            done="__DONE__",
        )
        self.assertIn("line 9: TAP after completion marker", report["issues"])
        self.assertIn("line 10: TAP after completion marker", report["issues"])
        row = report["entries"]["mm:a"]
        self.assertEqual((row["status"], row["start"], row["verdicts"]), ("NO_RESULT", 2, []))
        self.assertEqual(row["parents"], [])
        self.assertEqual([(s["path"], s["line"]) for s in row["subs"]], [(["early"], 7)])
        self.assertTrue(row["subs"][0]["unresolved_path"])

    def test_orphan_duration_block_is_not_merged_with_previous_entry(self):
        report = parse(
            [
                "ok 1 - mm/a",
                "#   duration 1s",
                "#   1..1",
                "#   ok 1 x",
                "#   duration 1s",
                "#   1..1",
                "#   ok 1 z",
                "1..2",
            ],
            ["mm:a", "mm:b"],
        )
        self.assertEqual([s["name"] for s in report["entries"]["mm:a"]["subs"]], ["x"])
        self.assertIn("orphan", " ".join(report["issues"]))

    def test_numbering_resynchronizes_after_loss(self):
        report = parse(
            ["1..4", "ok 1 - mm/a", "ok 3 - mm/c", "ok 4 - mm/d"], ["mm:a", "mm:b", "mm:c", "mm:d"]
        )
        issues = " ".join(report["issues"])
        self.assertIn("number 3", issues)
        self.assertNotIn("number 4", issues)
        self.assertNotIn("order", issues)
        self.assertEqual(report["entries"]["mm:d"]["line"], 4)

    def test_standalone_loss_markers_do_not_become_test_names(self):
        for marker in [
            "# ... [truncated]",
            "[125 bytes omitted]",
            "# [lines skipped: 2]",
            "# [omitted 64 lines]",
        ]:
            with self.subTest(marker=marker):
                report = parse(["1..1", "# selftests: mm: a", marker, "ok 1 - mm/a"], ["mm:a"])
                self.assertIn("line 3", " ".join(report["issues"]))
                self.assertEqual(report["entries"]["mm:a"]["subs"], [])

    def test_trailing_plan_after_loss_is_mismatched_not_misplaced(self):
        report = parse(["ok 1 - mm/a", "ok 3 - mm/c", "1..3"], ["mm:a", "mm:b", "mm:c"])
        issues = " ".join(report["issues"])
        self.assertIn("top plan 3, saw 2", issues)
        self.assertNotIn("misplaced", issues)
