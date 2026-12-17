#!/usr/bin/env python3
"""Unit tests verifying that verify_integrity.py catches regressions and discrepancies."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VERIFIER = REPO_ROOT / "tools" / "verify_integrity.py"


class TestVerifyIntegrity(unittest.TestCase):
    def test_baseline_passes(self):
        """Baseline repository must pass all integrity checks with exit code 0."""
        res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Baseline verification failed:\n{res.stdout}\n{res.stderr}")
        self.assertIn("OVERALL RESULT: PASSED", res.stdout)

    def test_broken_link_detected(self):
        """Verifier must detect broken relative links."""
        dash = REPO_ROOT / "KSELFTEST_DASHBOARD.md"
        original = dash.read_text(encoding="utf-8")
        try:
            dash.write_text(original + "\n[Broken Link](docs/kselftest/nonexistent_file.md)\n", encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("Broken link target", res.stdout)
        finally:
            dash.write_text(original, encoding="utf-8")

    def test_broken_anchor_detected(self):
        """Verifier must detect broken anchors with exact matching."""
        dash = REPO_ROOT / "KSELFTEST_DASHBOARD.md"
        original = dash.read_text(encoding="utf-8")
        try:
            dash.write_text(original + "\n[Broken Anchor](docs/kselftest/INDEX.md#nonexistent-anchor)\n", encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("Exact case-sensitive anchor '#nonexistent-anchor' not found", res.stdout)
        finally:
            dash.write_text(original, encoding="utf-8")

    def test_case_sensitive_anchor_mismatch_detected(self):
        """Verifier must detect case-sensitive anchor mismatches (e.g. #Platform-info vs #platform-info)."""
        dash = REPO_ROOT / "KSELFTEST_DASHBOARD.md"
        original = dash.read_text(encoding="utf-8")
        try:
            dash.write_text(original + "\n[Case Mismatch](#Platform-info)\n", encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("Exact case-sensitive anchor '#Platform-info' not found", res.stdout)
        finally:
            dash.write_text(original, encoding="utf-8")

    def test_traceability_missing_case_detected(self):
        """Verifier must detect if a Makefile-enabled case is omitted from a layer."""
        hugetlb = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm" / "ksft-hugetlb.md"
        original = hugetlb.read_text(encoding="utf-8")
        try:
            # Remove write_to_hugetlbfs from Layer 3
            tampered = original.replace("write_to_hugetlbfs", "redacted_binary")
            hugetlb.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("Traceability error: 'write_to_hugetlbfs' not documented", res.stdout)
        finally:
            hugetlb.write_text(original, encoding="utf-8")

    def test_traceability_requires_real_hyperlink(self):
        """Verifier must require genuine markdown hyperlinks, not plain text path strings."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "`mm/ksft-hugetlb.md`")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_backticked_table_link(self):
        """Verifier must reject hyperlinks enclosed in backticks (non-clickable code spans)."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            # Wrap valid hyperlink in backticks: `[原子明细](mm/ksft-hugetlb.md)`
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "`[原子明细](mm/ksft-hugetlb.md)`")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_link_outside_table(self):
        """Verifier must reject genuine hyperlinks moved outside table rows into paragraphs."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            # Replace link in table row with plain text, and place link in paragraph above table
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", "## <a id=\"tests\"></a>Tests\n\nParagraph link: [原子明细](mm/ksft-hugetlb.md)\n")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_pipe_line_in_paragraph(self):
        """Verifier must reject isolated pipe lines in paragraphs without GFM table delimiters."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", "## <a id=\"tests\"></a>Tests\n\n| [原子明细](mm/ksft-hugetlb.md) |\n")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_fenced_code_block_links(self):
        """Verifier must reject links placed inside fenced markdown code blocks (``` or ~~~)."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            fake_block = "## <a id=\"tests\"></a>Tests\n\n```markdown\n| Header 1 | Header 2 |\n|---|---|\n| [原子明细](mm/ksft-hugetlb.md) | col2 |\n```\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", fake_block)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_tilde_inside_backtick_fence(self):
        """Verifier must reject fake tables inside backtick fences even if wrapped by tilde lines."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            fence_bypass = "## <a id=\"tests\"></a>Tests\n\n```\n~~~\n| H1 | H2 |\n|---|---|\n| [原子明细](mm/ksft-hugetlb.md) | c2 |\n~~~\n```\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", fence_bypass)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_indented_code_block_table(self):
        """Verifier must reject tables indented by 4 spaces (indented code blocks)."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            indented_bypass = "## <a id=\"tests\"></a>Tests\n\n    | H1 | H2 |\n    |---|---|\n    | [原子明细](mm/ksft-hugetlb.md) | c2 |\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", indented_bypass)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_mismatched_delimiter_columns(self):
        """Verifier must reject tables where delimiter column count does not match header column count."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            mismatch_bypass = "## <a id=\"tests\"></a>Tests\n\n| H1 | H2 | H3 |\n|---|---|\n| [原子明细](mm/ksft-hugetlb.md) | c2 | c3 |\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", mismatch_bypass)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_multibacktick_code_span(self):
        """Verifier must reject links enclosed in multi-backtick inline code spans."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            # Multi-backtick span e.g. `` `[原子明细](mm/ksft-hugetlb.md) ``
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "`` `[原子明细](mm/ksft-hugetlb.md) ``")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_escaped_hyperlink(self):
        """Verifier must reject links with escaped opening bracket e.g. \\[label](url)."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", r"\[原子明细](mm/ksft-hugetlb.md)")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_mixed_fence_closer(self):
        """Verifier must reject tables inside fences closed with mixed characters like ``~."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            mixed_fence_bypass = "## <a id=\"tests\"></a>Tests\n\n```\n| H1 | H2 |\n|---|---|\n| [原子明细](mm/ksft-hugetlb.md) | c2 |\n``~\n```\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", mixed_fence_bypass)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_space_tab_indented_table(self):
        """Verifier must reject tables indented by space + tab (CommonMark tab stop code blocks)."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            tabstop_bypass = "## <a id=\"tests\"></a>Tests\n\n \t| H1 | H2 |\n \t|---|---|\n \t| [原子明细](mm/ksft-hugetlb.md) | c2 |\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", tabstop_bypass)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_non_adjacent_delimiter(self):
        """Verifier must reject tables where delimiter does not immediately follow header."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            nonadj_bypass = "## <a id=\"tests\"></a>Tests\n\n| H1 | H2 | H3 |\n|---|---|\n|---|---|\n| [原子明细](mm/ksft-hugetlb.md) | c2 |\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", nonadj_bypass)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_even_backslash_code_span(self):
        """Verifier must reject links enclosed in code spans even if preceded by even backslashes."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", r"\\`` `[原子明细](mm/ksft-hugetlb.md) ``")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_escaped_closing_bracket(self):
        """Verifier must reject links with escaped closing bracket e.g. [label\\](url)."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", r"[原子明细\](mm/ksft-hugetlb.md)")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_accepts_even_backslash_valid_link(self):
        """Verifier must correctly accept valid links preceded by an even number of backslashes e.g. \\\\[label](url)."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", r"\\[原子明细](mm/ksft-hugetlb.md)")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"Expected 0 but got 1:\n{res.stdout}\n{res.stderr}")
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_tilde_inside_backtick_fence(self):
        """Verifier must reject fake tables inside backtick fences even if wrapped by tilde lines."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            fence_bypass = "## <a id=\"tests\"></a>Tests\n\n```\n~~~\n| H1 | H2 |\n|---|---|\n| [原子明细](mm/ksft-hugetlb.md) | c2 |\n~~~\n```\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", fence_bypass)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_indented_code_block_table(self):
        """Verifier must reject tables indented by 4 spaces (indented code blocks)."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            indented_bypass = "## <a id=\"tests\"></a>Tests\n\n    | H1 | H2 |\n    |---|---|\n    | [原子明细](mm/ksft-hugetlb.md) | c2 |\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", indented_bypass)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_mismatched_delimiter_columns(self):
        """Verifier must reject tables where delimiter column count does not match header column count."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "mm/ksft-hugetlb.md")
            mismatch_bypass = "## <a id=\"tests\"></a>Tests\n\n| H1 | H2 | H3 |\n|---|---|\n| [原子明细](mm/ksft-hugetlb.md) | c2 | c3 |\n"
            tampered = tampered.replace("## <a id=\"tests\"></a>Tests", mismatch_bypass)
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_multibacktick_code_span(self):
        """Verifier must reject links enclosed in multi-backtick inline code spans."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            # Multi-backtick span e.g. `` `[原子明细](mm/ksft-hugetlb.md) ``
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", "`` `[原子明细](mm/ksft-hugetlb.md) ``")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_traceability_rejects_escaped_hyperlink(self):
        """Verifier must reject links with escaped opening bracket e.g. \\[label](url)."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            tampered = original.replace("[原子明细](mm/ksft-hugetlb.md)", r"\[原子明细](mm/ksft-hugetlb.md)")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("does not contain valid clickable Markdown hyperlink to Layer 3 file 'mm/ksft-hugetlb.md'", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_metric_count_mismatch_detected(self):
        """Verifier must detect count mismatch between Layer 2 and Layer 3."""
        mm_l2 = REPO_ROOT / "docs" / "kselftest" / "subsystems" / "mm.md"
        original = mm_l2.read_text(encoding="utf-8")
        try:
            # Tamper with hugetlb count in Layer 2
            tampered = original.replace("**9 / 1 / 0**", "**8 / 1 / 0**")
            mm_l2.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("Count mismatch between Layer 2", res.stdout)
        finally:
            mm_l2.write_text(original, encoding="utf-8")

    def test_dashboard_total_mismatch_detected(self):
        """Verifier must detect total installed testcount math discrepancies."""
        dash = REPO_ROOT / "KSELFTEST_DASHBOARD.md"
        original = dash.read_text(encoding="utf-8")
        try:
            tampered = original.replace("**1,129 个**", "**1,200 个**")
            dash.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("Dashboard total mismatch", res.stdout)
        finally:
            dash.write_text(original, encoding="utf-8")

    def test_dashboard_psf_total_mismatch_detected(self):
        """Verifier must detect Dashboard P/S/F total row sum discrepancies."""
        dash = REPO_ROOT / "KSELFTEST_DASHBOARD.md"
        original = dash.read_text(encoding="utf-8")
        try:
            # Alter total latest counts in Dashboard total row
            tampered = original.replace("**459 / 520 / 80**", "**999 / 999 / 999**")
            dash.write_text(tampered, encoding="utf-8")
            res = subprocess.run([sys.executable, str(VERIFIER)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 1)
            self.assertIn("Dashboard Latest Total mismatch", res.stdout)
        finally:
            dash.write_text(original, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
