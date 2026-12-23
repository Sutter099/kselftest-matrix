"""Audit metadata for decoded serial evidence, opt-in only."""

import unittest

from ksledger.serial import parse


def entry(*body, detailed=True):
    lines = ["1..1", "# selftests: mm: a", *body, "ok 1 - mm/a"]
    return parse(iter(lines), ["mm:a"], detailed=detailed)["entries"]["mm:a"]


class DetailTests(unittest.TestCase):
    def test_wrapper_start_preserves_observed_children_without_inventing_parent_verdict(self):
        from ksledger import campaign, views

        key = "mm:ksft_gup_test.sh"
        child = "gup_test.private_write_thp.pin_user_pages"
        for command, name in [("./gup", "gup"), ("bash ./check.sh smoke", "check.sh smoke")]:
            with self.subTest(command=command):
                lines = [
                    "1..1", "# selftests: mm: ksft_gup_test.sh", "# TAP version 13",
                    "# # -------------", f"# # running {command}", "# # -------------",
                    "# # # [INFO] starting", "# # TAP version 13", "# # 1..60",
                    f"# # ok 1 {child}", "# # # RUN interrupted_child",
                    "not ok 1 selftests: mm: ksft_gup_test.sh # TIMEOUT 25 seconds",
                ]
                parsed = parse(lines, [key], detailed=True)
                row = parsed["entries"][key]
                self.assertEqual(row["status"], "TIMEOUT")
                self.assertEqual(row["parents"], [])
                self.assertEqual([(s["path"], s["status"], s["line"]) for s in row["subs"]],
                                 [([name, child], "PASS", 10)])
                sub = row["subs"][0]
                self.assertFalse(sub.get("unresolved_path"))
                self.assertFalse(sub.get("ambiguous"))
                self.assertEqual((sub["identity_source"], sub["identity_line"]), ("wrapper_start", 5))
                self.assertIn("inner plan 60, saw 1 results", " ".join(row["warnings"]))
                self.assertIn("missing inner parent verdict", " ".join(row["warnings"]))
                run = dict(parsed, id="A", installed=[key], planned=[key], base=None,
                           complete=False, actual_serial_sha256="")
                cases = campaign.results(run, {})["cases"]
                result = cases[campaign.identity(key, [name, child])]
                self.assertEqual(result["status"], "PASS")
                self.assertEqual(result["evidence"]["end"], 10)
                self.assertEqual(result["identity_evidence"]["end"], 5)
                rendered = views.status(result)
                self.assertIn('href="evidence/A/lines/1.html#L10"', rendered)
                self.assertIn('href="evidence/A/lines/1.html#L5"', rendered)
                self.assertIn("parent verdict missing", rendered)

    def test_incomplete_or_unframed_running_diagnostics_do_not_name_a_parent(self):
        for banner in [
            ["# # running ./gup"],
            ["# # -----", "# # running ./gup"],
            ["# # running ./gup", "# # -----"],
            ["# # -----", "# # running ./gup", "# # ------"],
            ["# # # -----", "# # # running ./gup", "# # # -----"],
        ]:
            with self.subTest(banner=banner):
                row = entry("# TAP version 13", *banner, "# # 1..1", "# # ok 1 leaf")
                self.assertTrue(row["subs"][0]["unresolved_path"])
                self.assertNotIn("identity_source", row["subs"][0])

    def test_wrapper_arguments_and_boundaries_keep_distinct_child_histories(self):
        row = entry(
            "# TAP version 13",
            "# # -----", "# # running ./probe --read", "# # -----",
            "# # 1..1", "# # ok 1 same",
            "# # -----", "# # running ./probe --write", "# # -----",
            "# # 1..1", "# # not ok 1 same", "# not ok 2 probe --write", "# 1..2",
        )
        self.assertEqual([(s["path"], s["status"]) for s in row["subs"]],
                         [(["probe --read", "same"], "PASS"), (["probe --write", "same"], "FAIL")])
        self.assertEqual(row["subs"][0]["identity_source"], "wrapper_start")
        self.assertNotIn("identity_source", row["subs"][1])
        self.assertEqual([p["path"] for p in row["parents"]], [["probe --write"]])
        self.assertFalse(any(s.get("ambiguous") for s in row["subs"]))

    def test_wrapper_start_and_closing_name_must_agree(self):
        for closing, unresolved in [("gup", False), ("other", True)]:
            with self.subTest(closing=closing):
                row = entry(
                    "# TAP version 13", "# 1..1",
                    "# # -----", "# # running ./gup", "# # -----",
                    "# # 1..1", "# # ok 1 leaf", f"# ok 1 {closing}",
                )
                self.assertEqual(bool(row["subs"][0].get("unresolved_path")), unresolved)
                self.assertNotIn("identity_source", row["subs"][0])
                if unresolved:
                    self.assertIn("wrapper start/verdict name mismatch", " ".join(row["warnings"]))
                else:
                    self.assertEqual(row["subs"][0]["path"], ["gup", "leaf"])
                    self.assertEqual(row["flags"], [])

    def test_repeated_wrapper_announcements_block_even_disjoint_children(self):
        row = entry(
            "# TAP version 13",
            "# # -----", "# # running ./gup", "# # -----",
            "# # 1..1", "# # ok 1 first",
            "# # -----", "# # running ./gup", "# # -----",
            "# # 1..1", "# # ok 1 second", "# ok 2 gup", "# 1..2",
        )
        self.assertEqual([s["path"] for s in row["subs"]], [["gup", "first"], ["gup", "second"]])
        self.assertTrue(all(s.get("ambiguous") for s in row["subs"]))

    def test_wrapper_start_does_not_leak_across_loss_or_restarted_tap(self):
        for boundary in ("# [5 lines omitted]", "# # TAP version 13"):
            with self.subTest(boundary=boundary):
                row = entry(
                    "# TAP version 13",
                    "# # -----", "# # running ./gup", "# # -----",
                    "# # 1..1", "# # ok 1 first", boundary,
                    "# # 1..1", "# # ok 1 second",
                )
                first, second = row["subs"]
                self.assertTrue(second["unresolved_path"])
                self.assertNotIn("identity_source", second)
                if "omitted" in boundary:
                    self.assertTrue(first["unresolved_path"])
                    self.assertNotIn("identity_source", first)
                else:
                    self.assertEqual(first["path"], ["gup", "first"])
                    self.assertEqual(first["identity_source"], "wrapper_start")

    def test_busybox_wrapper_separators_restore_interrupted_parent_context(self):
        for command, separator, expected in [
            ("./khugepaged", "-unnin--./k-u-e---ed", "khugepaged"),
            ("./uffd-unit-tests", "-unnin--./uffd-unit-tests", "uffd-unit-tests"),
            ("./mremap_test", "-unnin--./m-em--_test", "mremap_test"),
        ]:
            with self.subTest(command=command):
                row = entry("# TAP version 13", f"# # {separator}", f"# # running {command}",
                            f"# # {separator}", "# # TAP version 13", "# # 1..2", "# # ok 1 leaf")
                sub = row["subs"][0]
                self.assertEqual((sub["path"], sub["line"]), ([expected, "leaf"], 9))
                self.assertEqual((sub["identity_source"], sub["identity_line"]), ("wrapper_start", 5))
                self.assertFalse(sub.get("unresolved_path"))
                self.assertEqual(row["parents"], [])
                self.assertIn("missing inner parent verdict", " ".join(row["warnings"]))

    def test_busybox_wrapper_requires_exact_translation_and_both_separators(self):
        for opening, command, closing in [
            ("-unnin--./khuge---ed", "./khugepaged", "-unnin--./khuge---ed"),
            ("-unnin--./k-u-e---ed", "./khugepaged extra", "-unnin--./k-u-e---ed"),
            ("-unnin--./k-u-e---ed", "./khugepaged", "-unnin--./k-u-e---e"),
            ("arbitrary diagnostic", "./khugepaged", "arbitrary diagnostic"),
        ]:
            with self.subTest(opening=opening, command=command, closing=closing):
                row = entry("# TAP version 13", f"# # {opening}", f"# # running {command}",
                            f"# # {closing}", "# # 1..1", "# # ok 1 leaf")
                self.assertTrue(row["subs"][0]["unresolved_path"])
                self.assertNotIn("identity_source", row["subs"][0])

    def test_nested_emitter_payloads_keep_identity_across_status_and_order(self):
        fixtures = [
            ("mm:ksft_userfaultfd.sh", "uffd-unit-tests -f future", "future-case on anon",
             "SKIP future-case on anon (feature missing)", "UFFDIO_API (with /dev/userfaultfd)",
             "SKIP UFFDIO_API (with /dev/userfaultfd) (cannot open userfaultfd handle)", "SKIP"),
            ("mm:ksft_mremap.sh", "mremap_test", "mremap - Future layout (1KB-aligned)",
             "XFAIL mremap - Future layout (1KB-aligned)", "mremap - Other layout",
             "XFAIL mremap - Other layout", "XFAIL"),
            ("mm:ksft_thp.sh", "khugepaged", "collapse_future", "SKIP collapse_future: no source order",
             "collapse_other", "SKIP collapse_other", "SKIP"),
        ]
        for key, wrapper, first, first_reason, second, second_reason, status in fixtures:
            program = key.split(":")[1]
            for outcomes in [[f"ok 1 # {first_reason}", f"ok 2 # {second_reason}"],
                             [f"not ok 1 {second}", f"ok 2 {first}"]]:
                with self.subTest(key=key, outcomes=outcomes):
                    lines = ["1..1", f"# selftests: mm: {program}", "# TAP version 13", "# 1..1",
                             "# # -----", f"# # running ./{wrapper}", "# # -----", "# # 1..2",
                             *(f"# # {s}" for s in outcomes), f"# ok 1 {wrapper}",
                             f"ok 1 selftests: mm: {program}"]
                    rows = parse(lines, [key], detailed=True)["entries"][key]["subs"]
                    self.assertEqual({tuple(r["path"]) for r in rows}, {(wrapper, first), (wrapper, second)})
                    self.assertFalse(any(r.get("ambiguous") for r in rows))
                    if "#" in outcomes[0]:
                        self.assertEqual([r["status"] for r in rows], [status, status])
                        self.assertEqual([r["reason"] for r in rows], [first_reason, second_reason])
                        self.assertEqual([r["line"] for r in rows], [9, 10])
                        source = "skip_payload" if status == "SKIP" else "directive_payload"
                        self.assertEqual([r["identity_source"] for r in rows], [source, source])
                    else:
                        self.assertEqual([r["status"] for r in rows], ["FAIL", "PASS"])
                        self.assertTrue(all("identity_source" not in r for r in rows))

    def test_nested_payload_requires_prior_matching_program_not_late_parent(self):
        key = "mm:ksft_userfaultfd.sh"
        reason = "SKIP future-case on anon (feature missing)"
        for banner, prefix, closing in [
            ([], "# # ", "uffd-unit-tests"),
            (["# # running ./uffd-unit-tests"], "# # ", "uffd-unit-tests"),
            (["# # -----", "# # running ./other", "# # -----"], "# # ", "other"),
            (["# # -----", "# # running ./uffd-unit-tests", "# # -----"], "# # # ", "uffd-unit-tests"),
        ]:
            with self.subTest(banner=banner, prefix=prefix):
                lines = ["1..1", "# selftests: mm: ksft_userfaultfd.sh", "# TAP version 13", "# 1..1",
                         *banner, f"{prefix}1..1", f"{prefix}ok 1 # {reason}", f"# ok 1 {closing}",
                         "ok 1 selftests: mm: ksft_userfaultfd.sh"]
                sub = parse(lines, [key], detailed=True)["entries"][key]["subs"][0]
                self.assertTrue(sub["unnamed"])
                self.assertTrue(sub["unresolved_path"])
                self.assertNotIn("identity_source", sub)

    def test_nested_payload_context_does_not_cross_parent_restart_or_loss(self):
        key = "mm:ksft_userfaultfd.sh"
        reason = "SKIP future-case on anon (feature missing)"
        for boundary in [
            ["# # -----", "# # running ./other", "# # -----"],
            ["# # TAP version 13"], ["# [5 lines omitted]"],
        ]:
            with self.subTest(boundary=boundary):
                lines = ["1..1", "# selftests: mm: ksft_userfaultfd.sh", "# TAP version 13",
                         "# # -----", "# # running ./uffd-unit-tests", "# # -----", "# # 1..1",
                         f"# # ok 1 # {reason}", *boundary, "# # 1..1", f"# # ok 1 # {reason}",
                         "ok 1 selftests: mm: ksft_userfaultfd.sh"]
                first, second = parse(lines, [key], detailed=True)["entries"][key]["subs"]
                self.assertTrue(second["unnamed"])
                self.assertTrue(second["unresolved_path"])
                self.assertNotIn("identity_source", second)
                self.assertEqual(first["identity_source"], "skip_payload")
                if "omitted" in boundary[0]:
                    self.assertTrue(first["unresolved_path"])
                else:
                    self.assertEqual(first["path"], ["uffd-unit-tests", "future-case on anon"])
                    self.assertEqual(first["parent_identity_source"], "wrapper_start")
                    self.assertEqual(first["identity_line"], 5)

    def test_torn_or_free_nested_reasons_remain_unnamed(self):
        key = "mm:ksft_userfaultfd.sh"
        for reason in ["SKIP feature missing", "SKIP rw",
                       "SKIP rwnot ok 4 selftests: mm: ksft_userfaultfd.sh # TIMEOUT 25 seconds",
                       "SKIP future-case on anon (feature missing) # TIMEOUT 25 seconds"]:
            with self.subTest(reason=reason):
                lines = ["1..1", "# selftests: mm: ksft_userfaultfd.sh", "# TAP version 13",
                         "# # -----", "# # running ./uffd-unit-tests", "# # -----", "# # 1..1",
                         f"# # ok 1 # {reason}", "ok 1 selftests: mm: ksft_userfaultfd.sh"]
                sub = parse(lines, [key], detailed=True)["entries"][key]["subs"][0]
                self.assertEqual((sub["reason"], sub["line"]), (reason, 8))
                self.assertTrue(sub["unnamed"])
                self.assertTrue(sub["unresolved_path"])
                self.assertNotIn("identity_source", sub)

    def test_old_userfault_banner_recovers_complete_results_but_not_torn_skip(self):
        key = "mm:ksft_userfaultfd.sh"
        reason = "SKIP register-ioctls on anon (feature missing)"
        lines = ["1..1", "# selftests: mm: ksft_userfaultfd.sh", "# TAP version 13",
                 "# # -unnin--./uffd-unit-tests", "# # running ./uffd-unit-tests",
                 "# # -unnin--./uffd-unit-tests", "# # # [INFO] detected hugetlb page size: 2048 KiB",
                 "# # TAP version 13", "# # 1..114", "# # ok 1 UFFDIO_API (with syscall)",
                 f"# # ok 2 # {reason}", "# # ok 3 # SKIP rw",
                 "not ok 1 selftests: mm: ksft_userfaultfd.sh # TIMEOUT 25 seconds"]
        row = parse(lines, [key], detailed=True)["entries"][key]
        passed, skipped, torn = row["subs"]
        self.assertEqual((passed["path"], passed["status"], passed["line"]),
                         (["uffd-unit-tests", "UFFDIO_API (with syscall)"], "PASS", 10))
        self.assertEqual((skipped["path"], skipped["status"], skipped["line"], skipped["reason"]),
                         (["uffd-unit-tests", "register-ioctls on anon"], "SKIP", 11, reason))
        self.assertEqual((skipped["identity_source"], skipped["parent_identity_source"], skipped["identity_line"]),
                         ("skip_payload", "wrapper_start", 5))
        self.assertEqual((torn["reason"], torn["line"]), ("SKIP rw", 12))
        self.assertTrue(torn["unnamed"] and torn["unresolved_path"])
        self.assertEqual(row["parents"], [])
        self.assertEqual(row["status"], "TIMEOUT")
        self.assertIn("inner plan 114, saw 3 results", " ".join(row["warnings"]))

    def test_standard_nested_names_bypass_compatibility_even_with_directives(self):
        from unittest.mock import patch

        from ksledger import _serial_compat as compat

        for key, wrapper in [("mm:ksft_userfaultfd.sh", "uffd-unit-tests"),
                             ("mm:ksft_mremap.sh", "mremap_test"),
                             ("mm:ksft_thp.sh", "khugepaged")]:
            program = key.split(":")[1]
            with self.subTest(key=key), patch.object(
                compat, "directive_identity", side_effect=AssertionError("named result adapted")
            ):
                lines = ["1..1", f"# selftests: mm: {program}", "# TAP version 13", "# 1..1",
                         "# # -----", f"# # running ./{wrapper}", "# # -----", "# # 1..2",
                         "# # ok 1 real name # SKIP different name", "# # not ok 2 other name # XFAIL reason",
                         f"# ok 1 {wrapper}", f"ok 1 selftests: mm: {program}"]
                rows = parse(lines, [key], detailed=True)["entries"][key]["subs"]
                self.assertEqual([(r["path"], r["status"]) for r in rows], [
                    ([wrapper, "real name"], "SKIP"), ([wrapper, "other name"], "XFAIL"),
                ])
                self.assertTrue(all("identity_source" not in r for r in rows))

    def test_direct_adapters_do_not_apply_to_nested_programs(self):
        for key, reason in [("alloc_tag:allocinfo_ioctl_test", "SKIP Skipping test_filename_filter"),
                            ("cgroup:test_core", "SKIP test_cgcore_future"),
                            ("vDSO:vdso_test_abi", "SKIP __vdso_time"),
                            ("timers:nanosleep", "SKIP CLOCK_BOOTTIME_ALARM")]:
            collection, program = key.split(":")
            with self.subTest(key=key):
                lines = ["1..1", f"# selftests: {collection}: {program}", "# 1..1", "# # 1..1",
                         f"# # ok 1 # {reason}", "# ok 1 wrapper", f"ok 1 selftests: {collection}: {program}"]
                sub = parse(lines, [key], detailed=True)["entries"][key]["subs"][0]
                self.assertTrue(sub["unnamed"] and sub["unresolved_path"])
                self.assertNotIn("identity_source", sub)

    def test_nested_adapter_requires_both_entry_and_agreeing_parent(self):
        reason = "SKIP future-case on anon (feature missing)"
        for program, closing, named in [("other.sh", "uffd-unit-tests", False),
                                        ("ksft_userfaultfd.sh", "other", True)]:
            key = f"mm:{program}"
            with self.subTest(program=program, closing=closing):
                lines = ["1..1", f"# selftests: mm: {program}", "# TAP version 13", "# 1..1",
                         "# # -----", "# # running ./uffd-unit-tests", "# # -----", "# # 1..1",
                         f"# # ok 1 # {reason}", f"# ok 1 {closing}", f"ok 1 selftests: mm: {program}"]
                row = parse(lines, [key], detailed=True)["entries"][key]
                sub = row["subs"][0]
                self.assertTrue(sub["unresolved_path"])
                self.assertEqual(not sub.get("unnamed", False), named)
                if named:
                    self.assertEqual(sub["path"], ["future-case on anon"])
                    self.assertIn("wrapper start/verdict name mismatch", " ".join(row["warnings"]))

    def test_restored_wrapper_does_not_disambiguate_repeated_thp_names(self):
        key = "mm:ksft_thp.sh"
        lines = ["1..1", "# selftests: mm: ksft_thp.sh", "# TAP version 13",
                 "# # -unnin--./k-u-e---ed", "# # running ./khugepaged", "# # -unnin--./k-u-e---ed",
                 "# # 1..2", "# # ok 1 collapse_full", "# # not ok 2 collapse_full",
                 "not ok 1 selftests: mm: ksft_thp.sh # TIMEOUT 25 seconds"]
        rows = parse(lines, [key], detailed=True)["entries"][key]["subs"]
        self.assertEqual([r["path"] for r in rows], [["khugepaged", "collapse_full"]] * 2)
        self.assertTrue(all(r["ambiguous"] and not r.get("unresolved_path") for r in rows))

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
