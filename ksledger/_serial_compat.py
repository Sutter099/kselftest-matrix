"""Removable adapters for nonstandard identities in archived selftest output.

These recognize emitter formats, not test ordinals or lists of known cases.
The detailed parser calls them only for unnamed results. Standard TAP names
and the sealed-review parser do not depend on these adapters.
"""

import re


# Sources below are relative to tools/testing/selftests/ in upstream Linux:
# https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/tools/testing/selftests
_DIRECTIVE_IDENTITIES = {
    # riscv/abi/pointer_masking.c: the PMLEN and operation identify the test.
    "riscv:pointer_masking": re.compile(
        r"SKIP (PMLEN=(?:[0-9]|1[0-6]) (?:PR_GET_TAGGED_ADDR_CTRL|constraint|validity))"
    ),
    # alloc_tag/allocinfo_ioctl_test.c: skip("Skipping %s", name), result(..., name).
    "alloc_tag:allocinfo_ioctl_test": re.compile(
        r"SKIP Skipping ([A-Za-z_][A-Za-z0-9_]*)"
    ),
    # cgroup/test_{core,cpu,memcontrol}.c: every outcome prints tests[i].name.
    # test_stress.sh invokes test_core; repeated names remain ambiguous.
    "cgroup:test_core": re.compile(r"SKIP (test_cgcore_[A-Za-z0-9_]+)"),
    "cgroup:test_cpu": re.compile(r"SKIP (test_cpucg_[A-Za-z0-9_]+)"),
    "cgroup:test_memcontrol": re.compile(r"SKIP (test_memcg_[A-Za-z0-9_]+)"),
    "cgroup:test_stress.sh": re.compile(r"SKIP (test_cgcore_[A-Za-z0-9_]+)"),
    # net/udp_splice_checksum.c: "%s %s %s: %s", family, connection, name, reason.
    "net:udp_splice_checksum": re.compile(
        r"SKIP ((?:IPv4|IPv6|IPv4-mapped) (?:unconnected|connected) "
        r"[a-z0-9]+(?:-[a-z0-9]+)*): [^#\r\n]+"
    ),
    # vDSO/vdso_test_abi.c and vdso_config.h: symbol, optionally clock name.
    "vDSO:vdso_test_abi": re.compile(
        r"SKIP (__(?:vdso|kernel)_[A-Za-z0-9_]+(?: CLOCK_[A-Z0-9_]+)?)"
    ),
    # timers/nanosleep.c: the same clock + optional variant in every outcome.
    "timers:nanosleep": re.compile(r"SKIP (CLOCK_[A-Z0-9_]+(?: \(remaining\))?)"),
}

# Require an already observed run_vmtests.sh command, never a later parent
# verdict. A different program in the same shell wrapper must not inherit a rule.
_WRAPPED_IDENTITIES = {
    # mm/uffd-unit-tests.c: current_test = "%s on %s", test->name, mem_type->name;
    # uffd_test_skip emits "%s (%s)", current_test, message. The API tests use
    # "UFFDIO_API (with %s)". Keep that inner parenthesis as part of the name.
    ("mm:ksft_userfaultfd.sh", "uffd-unit-tests"): re.compile(
        r"SKIP ((?:[a-z0-9]+(?:-[a-z0-9]+)* on [a-z0-9]+(?:-[a-z0-9]+)*|"
        r"UFFDIO_API \(with (?:syscall|/dev/userfaultfd)\))) \([^#\r\n]+\)"
    ),
    # mm/mremap_test.c: run_mremap_test_case prints test_case.name in XFAIL,
    # PASS and FAIL. No diagnostic-to-name substitution for global skips.
    ("mm:ksft_mremap.sh", "mremap_test"): re.compile(r"XFAIL (mremap - [^#\r\n]+)"),
    # mm/khugepaged.c: __func__, optionally followed by ": <skip reason>".
    # Context/order is not present in these names; duplicates stay ambiguous.
    ("mm:ksft_thp.sh", "khugepaged"): re.compile(
        r"SKIP ([a-z][a-z0-9_]+)(?:: [^#\r\n]+)?"
    ),
}


def directive_identity(key: str, reason: str, depth: int, wrapper: str | None) -> str:
    if depth == 1:
        rule = _DIRECTIVE_IDENTITIES.get(key)
    elif depth == 2 and wrapper:
        rule = _WRAPPED_IDENTITIES.get((key, wrapper.partition(" ")[0]))
    else:
        return ""
    if rule and (match := rule.fullmatch(reason)):
        return match[1]
    return ""


# run_vmtests.sh derives sep from title with tr "[:graph:][:space:]" -.
# BusyBox tr supports space but not graph: expand()'s skip_bracket leaves the
# literal characters in [:graph:] in the translation set. This exactly explains
# the A02/A03 separators, e.g. "-unnin--./k-u-e---ed". Do not accept arbitrary
# repeated diagnostics or an approximately matching separator.
# https://raw.githubusercontent.com/mirror/busybox/master/coreutils/tr.c
_BUSYBOX_TR = str.maketrans({c: "-" for c in "[:graph:] \t\n\v\f\r"})


def busybox_separator(separator: str, title: str | None = None) -> bool:
    if title is None:
        return separator.startswith("-unnin--")
    return separator == title.translate(_BUSYBOX_TR)
