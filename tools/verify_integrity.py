#!/usr/bin/env python3
"""Automated consistency and integrity verification for kselftest multi-layer knowledge base.

Performs:
1. Exact Markdown link and anchor verification:
   Every relative link must resolve to a valid file. Every `#anchor` must match an
   explicit `<a id="...">` tag or an exact CommonMark heading slug. Substring matching
   is strictly prohibited.
2. Dynamic three-layer case traceability:
   Every Layer 3 file must be linked from its parent Layer 2 subsystem page.
   Every Layer 2 subsystem page must be linked from Layer 1 Dashboard.
   Cases enabled by Makefile fixes (write_to_hugetlbfs, va_high_addr_switch) must be
   verifiably documented and linked across all three layers.
3. Dynamic metric consistency:
   Table rows in Layer 2 linking to Layer 3 must have P/S/F counts that strictly match
   the atomic P/S/F counts declared in Layer 3.
   Dashboard totals must strictly match the sum of collection test counts.
"""
from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = REPO_ROOT / "KSELFTEST_DASHBOARD.md"
DOCS_DIR = REPO_ROOT / "docs" / "kselftest"
SUBSYSTEMS_DIR = DOCS_DIR / "subsystems"


def slugify(text: str) -> str:
    """GitHub / CommonMark heading slug generator."""
    clean = re.sub(r"<[^>]+>", "", text)
    clean = clean.strip().lower()
    clean = re.sub(r"[^\w\s\-]", "", clean)
    slug = re.sub(r"\s+", "-", clean)
    return slug


def extract_anchors_from_content(content: str) -> set[str]:
    """Collect all valid anchor IDs in a markdown document with strict exact case matching."""
    anchors = set()
    # 1. Explicit <a id="..."> and <a name="..."> tags (strictly case-sensitive)
    for match in re.finditer(r'<a\s+(?:id|name)=["\']([^"\']+)["\']', content, re.I):
        anchors.add(match.group(1))

    # 2. CommonMark heading slugs (lowercase by specification)
    for line in content.splitlines():
        h_match = re.match(r"^#{1,6}\s+(.+)$", line.strip())
        if h_match:
            heading_text = h_match.group(1)
            heading_text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading_text)
            anchors.add(slugify(heading_text))
    return anchors


class HTMLAnchors(HTMLParser):
    """Read real element IDs, never escaped markup from a serial line."""

    def __init__(self):
        super().__init__()
        self.ids: set[str] = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id" and value:
                self.ids.add(value)


def check_markdown_links() -> list[str]:
    """Verify that all relative markdown links and anchors resolve cleanly with exact matching."""
    errors = []
    anchors: dict[Path, set[str]] = {}
    md_files = list(REPO_ROOT.rglob("*.md"))
    link_pattern = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")

    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")
        for match in link_pattern.finditer(content):
            url = match.group(2).strip()
            if url.startswith(("http://", "https://", "mailto:")):
                continue

            target_path = md_file.parent
            target_file = md_file
            anchor = ""

            if "#" in url:
                file_part, anchor = url.split("#", 1)
                if file_part:
                    target_file = (target_path / file_part).resolve()
            else:
                target_file = (target_path / url).resolve()

            if not target_file.exists():
                errors.append(f"[{md_file.relative_to(REPO_ROOT)}] Broken link target: '{url}' -> {target_file}")
                continue

            if anchor:
                if target_file not in anchors:
                    target_content = target_file.read_text(encoding="utf-8")
                    if target_file.suffix.lower() == ".html":
                        parser = HTMLAnchors()
                        parser.feed(target_content)
                        parser.close()
                        anchors[target_file] = parser.ids
                    else:
                        anchors[target_file] = extract_anchors_from_content(target_content)

                if anchor not in anchors[target_file]:
                    errors.append(
                        f"[{md_file.relative_to(REPO_ROOT)}] Exact case-sensitive anchor '#{anchor}' not found in {target_file.relative_to(REPO_ROOT)}"
                    )

    return errors


def extract_markdown_links_from_text(text: str) -> list[str]:
    """Extract all clickable markdown link targets from text respecting escape parity and code spans."""
    # Step 1: Replace unescaped inline code spans with spaces of equal length.
    # A backtick is escaped if preceded by an odd number of backslashes.
    # If no matching closer is found for a backtick run, advance past the entire run so suffixes are not misparsed.
    cleaned = []
    i = 0
    n = len(text)
    while i < n:
        bs_count = 0
        j = i - 1
        while j >= 0 and text[j] == "\\":
            bs_count += 1
            j -= 1
        if bs_count % 2 == 0 and text[i] == "`":
            b_len = 0
            while i + b_len < n and text[i + b_len] == "`":
                b_len += 1
            closer_regex = re.compile(rf"(?<!`)(`{{{b_len}}})(?!`)")
            m = closer_regex.search(text, i + b_len)
            if m:
                span_len = m.end() - i
                cleaned.append(" " * span_len)
                i = m.end()
                continue
            else:
                cleaned.append(text[i:i + b_len])
                i += b_len
                continue
        cleaned.append(text[i])
        i += 1
    no_code = "".join(cleaned)

    # Step 2: Scan no_code for unescaped [label](target)
    links = []
    i = 0
    m = len(no_code)
    while i < m:
        # An opening bracket is unescaped iff preceded by an even number of backslashes
        bs_count = 0
        j = i - 1
        while j >= 0 and no_code[j] == "\\":
            bs_count += 1
            j -= 1
        if bs_count % 2 == 0 and no_code[i] == "[":
            # Scan for unescaped closing ']'
            k = i + 1
            label_end = -1
            while k < m:
                bs_k = 0
                p = k - 1
                while p >= 0 and no_code[p] == "\\":
                    bs_k += 1
                    p -= 1
                if bs_k % 2 == 0 and no_code[k] == "]":
                    label_end = k
                    break
                k += 1
            if label_end != -1 and label_end + 1 < m and no_code[label_end + 1] == "(":
                target_start = label_end + 2
                target_end = no_code.find(")", target_start)
                if target_end != -1:
                    target = no_code[target_start:target_end].strip()
                    links.append(target)
                    i = target_end + 1
                    continue
        i += 1
    return links


def extract_tests_table_links(markdown_text: str) -> list[str]:
    """Extract links belonging strictly to a genuine GFM Markdown table under ## Tests."""
    in_tests = False
    in_code_block = False
    active_fence_char = ""
    active_fence_len = 0
    in_table = False
    header_seen = False
    delimiter_seen = False
    expected_cols = 0
    table_links = []

    for line in markdown_text.splitlines():
        # CommonMark indentation: 4 spaces or tab equivalents count as indented code blocks
        col = 0
        for ch in line:
            if ch == " ":
                col += 1
            elif ch == "\t":
                col += 4 - (col % 4)
            else:
                break

        # Check code fence: by CommonMark specification, code fences CANNOT be indented >= 4 columns
        if col < 4:
            fence_match = re.match(r"^(`{3,}|~{3,})(.*)$", line.strip())
            if fence_match:
                f_str = fence_match.group(1)
                f_char = f_str[0]
                f_len = len(f_str)
                rest = fence_match.group(2).strip()
                if not in_code_block:
                    in_code_block = True
                    active_fence_char = f_char
                    active_fence_len = f_len
                    in_table = False
                    header_seen = False
                    delimiter_seen = False
                    continue
                else:
                    if f_char == active_fence_char and f_len >= active_fence_len and not rest:
                        in_code_block = False
                        active_fence_char = ""
                        active_fence_len = 0
                    continue

        if in_code_block:
            continue

        if col >= 4:
            # Indented code block or indented blank line breaks GFM table header-delimiter adjacency
            in_table = False
            header_seen = False
            delimiter_seen = False
            continue

        stripped = line.strip()

        # Check for ## Tests section heading
        if 'id="tests"' in stripped or stripped.startswith("## Tests"):
            in_tests = True
            in_table = False
            header_seen = False
            delimiter_seen = False
            continue
        elif in_tests and stripped.startswith("## "):
            in_tests = False
            in_table = False
            break

        if not in_tests:
            continue

        if stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 2:
            cells = [c.strip() for c in stripped.split("|")[1:-1]]

            is_delimiter_syntax = all(re.match(r"^:?-+:?$", c) for c in cells) and len(cells) >= 2

            if not header_seen:
                if is_delimiter_syntax:
                    # GFM specification: a row of delimiter dashes cannot serve as a table header
                    continue
                header_seen = True
                expected_cols = len(cells)
                continue
            elif not delimiter_seen:
                # GFM Table requirement: delimiter row MUST immediately follow the header row with matching columns
                if is_delimiter_syntax and len(cells) == expected_cols:
                    delimiter_seen = True
                    in_table = True
                    continue
                else:
                    # Delimiter did not match; if this row is not delimiter syntax, it can be a new header
                    if not is_delimiter_syntax:
                        header_seen = True
                        expected_cols = len(cells)
                    else:
                        header_seen = False
                    in_table = False
                    continue

            if in_table and delimiter_seen:
                if len(cells) == expected_cols:
                    links = extract_markdown_links_from_text(stripped)
                    table_links.extend(links)
                continue
        else:
            in_table = False
            header_seen = False
            delimiter_seen = False

    return table_links


def check_three_layer_traceability() -> list[str]:
    """Verify three-layer drilldown traceability from Dashboard down to atomic testcases."""
    errors = []
    if not DASHBOARD.exists():
        return [f"Dashboard file {DASHBOARD} does not exist"]

    dashboard_text = DASHBOARD.read_text(encoding="utf-8")

    # 1. Makefile-enabled testcase cross-layer traceability
    enabled_cases = [
        {
            "case_name": "write_to_hugetlbfs",
            "layer1_pattern": r"write_to_hugetlbfs",
            "layer2_file": SUBSYSTEMS_DIR / "mm.md",
            "layer3_file": SUBSYSTEMS_DIR / "mm" / "ksft-hugetlb.md",
        },
        {
            "case_name": "va_high_addr_switch",
            "layer1_pattern": r"va_high_addr_switch",
            "layer2_file": SUBSYSTEMS_DIR / "mm.md",
            "layer3_file": SUBSYSTEMS_DIR / "mm" / "ksft-hugevm.md",
        },
    ]

    for item in enabled_cases:
        name = item["case_name"]
        # Check Layer 1
        if not re.search(item["layer1_pattern"], dashboard_text):
            errors.append(f"Traceability error: '{name}' not documented in Layer 1 Dashboard ({DASHBOARD.name})")

        # Check Layer 2
        l2_file = item["layer2_file"]
        if not l2_file.exists():
            errors.append(f"Traceability error: Layer 2 file {l2_file} does not exist")
        else:
            l2_text = l2_file.read_text(encoding="utf-8")
            if name not in l2_text:
                errors.append(f"Traceability error: '{name}' not documented in Layer 2 Subsystem ({l2_file.name})")

        # Check Layer 3
        l3_file = item["layer3_file"]
        if not l3_file.exists():
            errors.append(f"Traceability error: Layer 3 file {l3_file} does not exist")
        else:
            l3_text = l3_file.read_text(encoding="utf-8")
            if name not in l3_text:
                errors.append(f"Traceability error: '{name}' not documented in Layer 3 Atomic Detail ({l3_file.name})")

    # 2. Check every Layer 3 markdown is linked from Layer 2, and Layer 2 from Layer 1
    for l3_path in sorted(SUBSYSTEMS_DIR.glob("*/*.md")):
        subsystem_name = l3_path.parent.name
        parent_l2 = SUBSYSTEMS_DIR / f"{subsystem_name}.md"
        if not parent_l2.exists():
            errors.append(f"Layer 2 file {parent_l2.name} missing for Layer 3 file {l3_path.name}")
            continue

        l2_text = parent_l2.read_text(encoding="utf-8")
        rel_link = f"{subsystem_name}/{l3_path.name}"

        # Strictly verify that Layer 2 Tests table contains an authentic clickable Markdown hyperlink
        actual_table_links = extract_tests_table_links(l2_text)
        has_clickable_link = any(
            link == rel_link or link.startswith(f"{rel_link}#") for link in actual_table_links
        )
        if not has_clickable_link:
            errors.append(
                f"Layer 2 file {parent_l2.name} Tests table does not contain valid clickable Markdown hyperlink to Layer 3 file '{rel_link}'"
            )

        # Check Layer 1 links to Layer 2 using real Markdown hyperlink syntax
        l1_link = f"docs/kselftest/subsystems/{subsystem_name}.md"
        l1_link_pattern = re.compile(rf"\[[^\]]+\]\({re.escape(l1_link)}(?:#[^)]+)?\)")
        if not l1_link_pattern.search(dashboard_text):
            errors.append(f"Layer 1 Dashboard does not contain valid Markdown hyperlink to Layer 2 file '{l1_link}'")

    return errors


def check_metric_consistency() -> list[str]:
    """Parse Layer 2 tables and Layer 3 summaries dynamically and ensure P/S/F counts match."""
    errors = []

    # 1. Parse Layer 2 tables for rows linking to Layer 3 files
    for l2_file in sorted(SUBSYSTEMS_DIR.glob("*.md")):
        l2_text = l2_file.read_text(encoding="utf-8")
        lines = l2_text.splitlines()

        in_tests_section = False
        for line in lines:
            stripped = line.strip()
            if 'id="tests"' in stripped or stripped.startswith("## Tests"):
                in_tests_section = True
                continue
            elif in_tests_section and stripped.startswith("## "):
                in_tests_section = False
                continue

            if not in_tests_section or not stripped.startswith("|") or "原子下钻明细" in stripped or "---" in stripped:
                continue

            cells = [c.strip() for c in line.split("|")[1:-1]]
            if len(cells) < 5:
                continue

            # Check if last cell has link to Layer 3 file
            link_match = re.search(r"\[([^\]]+)\]\(([^)]+\.md)\)", cells[-1])
            if not link_match:
                continue

            l3_rel = link_match.group(2)
            l3_file = (l2_file.parent / l3_rel).resolve()
            if not l3_file.exists():
                errors.append(f"[{l2_file.name}] Linked Layer 3 file does not exist: {l3_rel}")
                continue

            # Extract P/S/F from Layer 2 row: e.g. "**9 / 1 / 0**" or "1 / 0 / 0"
            row_psf_match = re.search(r"(\d+)\s*/\s*(\d+)\s*/\s*(\d+)", line)
            if not row_psf_match:
                continue

            l2_p, l2_s, l2_f = map(int, row_psf_match.groups())

            # Parse Layer 3 atomic summary
            l3_text = l3_file.read_text(encoding="utf-8")
            l3_psf_match = re.search(r"(\d+)\s+PASS\s*/\s*(\d+)\s+SKIP\s*/\s*(\d+)\s+FAIL", l3_text)
            if not l3_psf_match:
                errors.append(f"[{l3_file.name}] Could not find 'X PASS / Y SKIP / Z FAIL' summary pattern")
                continue

            l3_p, l3_s, l3_f = map(int, l3_psf_match.groups())

            if (l2_p, l2_s, l2_f) != (l3_p, l3_s, l3_f):
                errors.append(
                    f"Count mismatch between Layer 2 ({l2_file.name}) [{l2_p}/{l2_s}/{l2_f}] "
                    f"and Layer 3 ({l3_file.name}) [{l3_p}/{l3_s}/{l3_f}]"
                )

    # 2. Check Dashboard total installed tests math and scoreboard sums
    if DASHBOARD.exists():
        dash_text = DASHBOARD.read_text(encoding="utf-8")
        total_match = re.search(r"安装测试用例数\*{0,2}\s*\|\s*\*{0,2}([0-9,]+)\s*个", dash_text)
        if total_match:
            declared_total = int(total_match.group(1).replace(",", ""))
            scoreboard_counts = []
            for line in dash_text.splitlines():
                if line.strip().startswith("| **`") or line.strip().startswith("| **其他"):
                    cells = [c.strip() for c in line.split("|")[1:-1]]
                    if len(cells) >= 4 and cells[3].isdigit():
                        scoreboard_counts.append(int(cells[3]))

            table_sum = sum(scoreboard_counts)
            if declared_total != table_sum:
                errors.append(
                    f"Dashboard total mismatch: header declares {declared_total}, scoreboard table sums to {table_sum}"
                )

        # Parse and verify scoreboard total row sums for Baseline and Latest
        baseline_p, baseline_s, baseline_f = 0, 0, 0
        latest_p, latest_s, latest_f = 0, 0, 0
        total_row_cells = None

        for line in dash_text.splitlines():
            sline = line.strip()
            if sline.startswith("| **`") or sline.startswith("| **其他"):
                cells = [c.strip() for c in sline.split("|")[1:-1]]
                if len(cells) >= 6:
                    b_match = re.search(r"(\d+)\s*/\s*(\d+)\s*/\s*(\d+)", cells[4])
                    if b_match:
                        bp, bs, bf = map(int, b_match.groups())
                        baseline_p += bp
                        baseline_s += bs
                        baseline_f += bf
                    l_match = re.search(r"(\d+)\s*/\s*(\d+)\s*/\s*(\d+)", cells[5])
                    if l_match:
                        lp, ls, lf = map(int, l_match.groups())
                        latest_p += lp
                        latest_s += ls
                        latest_f += lf
            elif sline.startswith("| **总体合计**"):
                total_row_cells = [c.strip() for c in sline.split("|")[1:-1]]

        if total_row_cells and len(total_row_cells) >= 6:
            tot_b_match = re.search(r"(\d+)\s*/\s*(\d+)\s*/\s*(\d+)", total_row_cells[4])
            if tot_b_match:
                tb_p, tb_s, tb_f = map(int, tot_b_match.groups())
                if (tb_p, tb_s, tb_f) != (baseline_p, baseline_s, baseline_f):
                    errors.append(
                        f"Dashboard Baseline Total mismatch: declared [{tb_p}/{tb_s}/{tb_f}] != row sum [{baseline_p}/{baseline_s}/{baseline_f}]"
                    )
            tot_l_match = re.search(r"(\d+)\s*/\s*(\d+)\s*/\s*(\d+)", total_row_cells[5])
            if tot_l_match:
                tl_p, tl_s, tl_f = map(int, tot_l_match.groups())
                if (tl_p, tl_s, tl_f) != (latest_p, latest_s, latest_f):
                    errors.append(
                        f"Dashboard Latest Total mismatch: declared [{tl_p}/{tl_s}/{tl_f}] != row sum [{latest_p}/{latest_s}/{latest_f}]"
                    )

    return errors


def main() -> int:
    print("=================================================================")
    print(" Kselftest Knowledge Base Multi-Layer Integrity Checker")
    print(f" Repository: {REPO_ROOT}")
    print("=================================================================")

    # Step 1: Link Resolution
    print("\n[1/3] Checking exact Markdown relative links and anchors...")
    link_errors = check_markdown_links()
    if link_errors:
        print(f"  FAILED: Found {len(link_errors)} link / anchor issues:")
        for e in link_errors:
            print(f"    - {e}")
    else:
        print("  OK: All relative links and anchors resolved cleanly with exact matching.")

    # Step 2: Three-layer Traceability
    print("\n[2/3] Checking 3-layer testcase traceability (Dashboard -> Subsystem -> Atomic)...")
    trace_errors = check_three_layer_traceability()
    if trace_errors:
        print(f"  FAILED: Found {len(trace_errors)} traceability issues:")
        for e in trace_errors:
            print(f"    - {e}")
    else:
        print("  OK: All enabled cases cleanly traced through Layer 1, Layer 2, and Layer 3.")

    # Step 3: Metric Consistency
    print("\n[3/3] Checking P/S/F metric consistency between Layer 2 and Layer 3...")
    metric_errors = check_metric_consistency()
    if metric_errors:
        print(f"  FAILED: Found {len(metric_errors)} metric consistency issues:")
        for e in metric_errors:
            print(f"    - {e}")
    else:
        print("  OK: All atomic P/S/F counts match dynamically across subsystem and testcase levels.")

    print("\n-----------------------------------------------------------------")
    all_errors = link_errors + trace_errors + metric_errors
    if all_errors:
        print(f"OVERALL RESULT: FAILED ({len(all_errors)} errors detected)")
        return 1

    print("OVERALL RESULT: PASSED (100% integrity and cross-layer consistency)")
    print("-----------------------------------------------------------------")
    return 0


if __name__ == "__main__":
    sys.exit(main())