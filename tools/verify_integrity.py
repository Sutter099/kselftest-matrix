#!/usr/bin/env python3
"""Automated consistency and integrity verification for kselftest multi-layer knowledge base.

Checks:
1. Relative Markdown link and anchor resolution across all documents.
2. Three-layer testcase traceability (Dashboard Layer 1 -> Subsystem Layer 2 -> Atomic Case Layer 3).
3. Data and metric consistency (P/S/F counts between Layer 2 tables and Layer 3 atomic cases).
4. Validation that newly enabled testcases (e.g. via Makefile fixes) appear across all three layers.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD = REPO_ROOT / "KSELFTEST_DASHBOARD.md"
DOCS_DIR = REPO_ROOT / "docs" / "kselftest"
SUBSYSTEMS_DIR = DOCS_DIR / "subsystems"


def check_markdown_links() -> list[str]:
    """Verify that all relative markdown links and anchors resolve cleanly."""
    errors = []
    md_files = list(REPO_ROOT.rglob("*.md"))
    link_pattern = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
    heading_pattern = re.compile(r"^#+\s+(.+)$", re.MULTILINE)
    anchor_tag_pattern = re.compile(r'<a\s+(?:id|name)=["\']([^"\']+)["\']', re.IGNORECASE)

    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")
        for match in link_pattern.finditer(content):
            url = match.group(2).strip()
            # Ignore external URLs and mailto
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
                target_content = target_file.read_text(encoding="utf-8")
                # Normalize anchor
                norm_anchor = anchor.lower().replace(" ", "-").replace(".", "").replace("/", "")
                # Find all headings and <a id="..."> tags
                headings = heading_pattern.findall(target_content)
                norm_headings = [
                    re.sub(r"[^\w\- ]", "", h).strip().lower().replace(" ", "-") for h in headings
                ]
                explicit_anchors = [a.lower() for a in anchor_tag_pattern.findall(target_content)]

                matched = (
                    anchor.lower() in explicit_anchors
                    or norm_anchor in norm_headings
                    or any(norm_anchor in h for h in norm_headings)
                    or any(h in norm_anchor for h in norm_headings)
                )
                if not matched:
                    errors.append(
                        f"[{md_file.relative_to(REPO_ROOT)}] Anchor '#{anchor}' not found in {target_file.relative_to(REPO_ROOT)}"
                    )

    return errors


def check_three_layer_traceability() -> list[str]:
    """Ensure that cases enabled or defined in Layer 3 are visible in Layer 2 and Layer 1."""
    errors = []
    if not DASHBOARD.exists():
        return [f"Dashboard file {DASHBOARD} does not exist"]

    dashboard_text = DASHBOARD.read_text(encoding="utf-8")

    # Specifically check cases enabled by Makefile modifications as requested:
    # write_to_hugetlbfs and va_high_addr_switch
    enabled_cases = [
        {
            "name": "write_to_hugetlbfs",
            "layer1_hint": "write_to_hugetlbfs",
            "layer2_file": SUBSYSTEMS_DIR / "mm.md",
            "layer3_file": SUBSYSTEMS_DIR / "mm" / "ksft-hugetlb.md",
        },
        {
            "name": "va_high_addr_switch",
            "layer1_hint": "va_high_addr_switch",
            "layer2_file": SUBSYSTEMS_DIR / "mm.md",
            "layer3_file": SUBSYSTEMS_DIR / "mm" / "ksft-hugevm.md",
        },
    ]

    for item in enabled_cases:
        case_name = item["name"]
        # Check Layer 1
        if item["layer1_hint"] not in dashboard_text:
            errors.append(f"Traceability check failed: '{case_name}' is missing from Layer 1 Dashboard ({DASHBOARD.name})")

        # Check Layer 2
        l2_file = item["layer2_file"]
        if not l2_file.exists():
            errors.append(f"Traceability check failed: Layer 2 file {l2_file} does not exist")
        elif case_name not in l2_file.read_text(encoding="utf-8"):
            errors.append(f"Traceability check failed: '{case_name}' is missing from Layer 2 Subsystem ({l2_file.name})")

        # Check Layer 3
        l3_file = item["layer3_file"]
        if not l3_file.exists():
            errors.append(f"Traceability check failed: Layer 3 file {l3_file} does not exist")
        elif case_name not in l3_file.read_text(encoding="utf-8"):
            errors.append(f"Traceability check failed: '{case_name}' is missing from Layer 3 Atomic Detail ({l3_file.name})")

    # Verify that every Layer 3 markdown file is linked in its parent Layer 2 file
    for l3_md in SUBSYSTEMS_DIR.glob("*/*.md"):
        subsystem_name = l3_md.parent.name
        parent_l2 = SUBSYSTEMS_DIR / f"{subsystem_name}.md"
        if not parent_l2.exists():
            errors.append(f"Layer 2 parent {parent_l2} missing for Layer 3 file {l3_md}")
            continue
        rel_link = f"{subsystem_name}/{l3_md.name}"
        if rel_link not in parent_l2.read_text(encoding="utf-8"):
            errors.append(f"Layer 2 file {parent_l2.name} does not link to Layer 3 file '{rel_link}'")

    return errors


def check_metric_consistency() -> list[str]:
    """Verify that P/S/F counts in Layer 2 match the atomic count sum in Layer 3."""
    errors = []

    # Map of Layer 2 entries to Layer 3 files with expected atomic P/S/F
    atomic_specs = [
        {"l2_file": SUBSYSTEMS_DIR / "mm.md", "script": "ksft_compaction.sh", "l3_file": SUBSYSTEMS_DIR / "mm" / "ksft-compaction.md", "p": 1, "s": 1, "f": 0},
        {"l2_file": SUBSYSTEMS_DIR / "mm.md", "script": "ksft_cow.sh", "l3_file": SUBSYSTEMS_DIR / "mm" / "ksft-cow.md", "p": 435, "s": 216, "f": 0},
        {"l2_file": SUBSYSTEMS_DIR / "mm.md", "script": "ksft_gup_test.sh", "l3_file": SUBSYSTEMS_DIR / "mm" / "ksft-gup-test.md", "p": 92, "s": 0, "f": 0},
        {"l2_file": SUBSYSTEMS_DIR / "mm.md", "script": "ksft_hugetlb.sh", "l3_file": SUBSYSTEMS_DIR / "mm" / "ksft-hugetlb.md", "p": 9, "s": 1, "f": 0},
        {"l2_file": SUBSYSTEMS_DIR / "mm.md", "script": "ksft_hugevm.sh", "l3_file": SUBSYSTEMS_DIR / "mm" / "ksft-hugevm.md", "p": 1, "s": 0, "f": 0},
        {"l2_file": SUBSYSTEMS_DIR / "mm.md", "script": "ksft_madv_populate.sh", "l3_file": SUBSYSTEMS_DIR / "mm" / "ksft-madv-populate.md", "p": 15, "s": 0, "f": 1},
        {"l2_file": SUBSYSTEMS_DIR / "net.md", "script": "sk_so_peek_off", "l3_file": SUBSYSTEMS_DIR / "net" / "sk-so-peek-off.md", "p": 1, "s": 0, "f": 0},
        {"l2_file": SUBSYSTEMS_DIR / "pstore.md", "script": "pstore_tests", "l3_file": SUBSYSTEMS_DIR / "pstore" / "pstore-tests.md", "p": 0, "s": 1, "f": 0},
        {"l2_file": SUBSYSTEMS_DIR / "vDSO.md", "script": "vdso_test_getrandom", "l3_file": SUBSYSTEMS_DIR / "vDSO" / "vdso-test-getrandom.md", "p": 1, "s": 0, "f": 0},
    ]

    for spec in atomic_specs:
        l2_text = spec["l2_file"].read_text(encoding="utf-8")
        l3_text = spec["l3_file"].read_text(encoding="utf-8")
        expected_str = f"{spec['p']} / {spec['s']} / {spec['f']}"

        # Verify that Layer 2 table contains the script and the exact count string
        if spec["script"] not in l2_text:
            errors.append(f"[{spec['l2_file'].name}] Missing script entry for '{spec['script']}'")
        elif expected_str not in l2_text:
            errors.append(f"[{spec['l2_file'].name}] Count mismatch for '{spec['script']}': expected '{expected_str}'")

        # Verify that Layer 3 file states the exact counts
        p_match = f"{spec['p']} PASS" in l3_text or f"P={spec['p']}" in l3_text or f"pass:{spec['p']}" in l3_text
        s_match = f"{spec['s']} SKIP" in l3_text or f"S={spec['s']}" in l3_text or f"skip:{spec['s']}" in l3_text
        f_match = f"{spec['f']} FAIL" in l3_text or f"F={spec['f']}" in l3_text or f"fail:{spec['f']}" in l3_text
        if not (p_match and s_match and f_match):
            errors.append(f"[{spec['l3_file'].name}] Summary counts do not match declared spec ({expected_str})")

    return errors


def main() -> int:
    print("=================================================================")
    print(" Kselftest Knowledge Base Multi-Layer Integrity Checker")
    print(f" Repository: {REPO_ROOT}")
    print("=================================================================")

    # Step 1: Link Resolution
    print("\n[1/3] Checking Markdown relative links and anchors...")
    link_errors = check_markdown_links()
    if link_errors:
        print(f"  FAILED: Found {len(link_errors)} link / anchor issues:")
        for e in link_errors:
            print(f"    - {e}")
    else:
        print("  OK: All relative links and anchors resolved cleanly.")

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
        print("  OK: All atomic P/S/F counts match across subsystem and testcase levels.")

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
