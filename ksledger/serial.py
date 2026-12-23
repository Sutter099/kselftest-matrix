"""Parse kselftest stdio runner TAP without modifying the serial evidence."""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from . import _kunit_parser as kunit
from . import _serial_compat as compat
from .kunit_printer import null_printer

_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_OFFICIAL = re.compile(r"selftests:\s*([^:\s]+):\s*(\S+)")
_PLAN = re.compile(r"1\.\.([0-9]{1,10})(?:\s+#\s*(.*))?")
_VERDICT = r"(not ok|ok)\s+([0-9]{1,10})"
_DESCRIPTION = r"\s+(?:-\s+)?(.+)"
_RESULT = re.compile(_VERDICT + _DESCRIPTION)
_TAP_LIKE = re.compile(r"(?:(?:not )?ok\b|\d+\.\.|K?TAP version\b|Bail out!)")
_LOSS = re.compile(
    r"\b(?:(?:lines?|bytes?) omitted|omitted \d+ (?:lines?|bytes?)|lines skipped: \d+|"
    r"(?:output|log) truncated|truncated output)\b|\[(?:truncated|omitted)\]",
    re.IGNORECASE,
)
_HEADER = re.compile(r"K?TAP version [0-9]+")
_PREFIX = re.compile(r"(?:#\s*)+")
_START = re.compile(r"#\s*(selftests:.*)")
_DURATION = re.compile(r"#(\s+)duration\s+\d+s\b")
_PLAN_COMMENT = re.compile(r"(?:\s+#\s*(.*))?")
_INLINE_COMMENT = re.compile(r"\s+#(?!\d)")
_KUNIT_STATUS = {
    kunit.TestStatus.SUCCESS: "PASS",
    kunit.TestStatus.FAILURE: "FAIL",
    kunit.TestStatus.SKIPPED: "SKIP",
}


@dataclass
class _TopPlan:
    start: int = 1
    offset: int = 0
    last_number: int = 0
    trailing: bool = False
    expected: int | None = None
    seen: int = 0

    def check(self, issues: list[str]) -> None:
        if self.expected is None:
            issues.append(f"line {self.start}: missing top plan")
        elif self.expected != self.seen:
            issues.append(f"line {self.start}: top plan {self.expected}, saw {self.seen} results")


def _status(kind: str, reason: str, default: str | None = None) -> str:
    directive = reason.upper()
    if re.match(r"(?:SKIP\s+)?TIMEOUT\b", directive):
        return "TIMEOUT"
    if re.match(r"EXIT(?:\s*=\s*|\s+)4\b", directive):
        return "SKIP"
    if match := re.match(r"(SKIP|XFAIL|XPASS|ERROR|TODO)\b", directive):
        if match[1] == "TODO":
            return "XPASS" if kind == "ok" else "XFAIL"
        return match[1]
    return default or ("PASS" if kind == "ok" else "FAIL")


def _inner_verdict(body: str, line: int, *, allow_unnamed: bool):
    # Normalize only whitespace and kselftest's name/diagnostic encoding.
    # The runner has already stripped its wrapper prefix. Keep the original
    # name and diagnostic as evidence; KUnit owns the verdict grammar.
    fields = 3 if body.startswith("not ") else 2
    words = body.split(None, fields)
    detail = words[fields] if len(words) > fields else ""
    if not detail and not allow_unnamed:
        return None
    payload = detail.removeprefix("- ")
    if payload.startswith("#"):
        name, reason = "", payload[1:].strip()
    elif comment := _INLINE_COMMENT.search(payload):
        name, reason = payload[: comment.start()].rstrip(), payload[comment.end() :].strip()
    else:
        name, reason = payload, ""
    normalized = " ".join(words[:fields])
    if name:
        # The harness uses literal hashes in parameterized names, e.g. "#1".
        normalized += " " + name.replace("#", "\ue000")
    if reason:
        normalized += " # " + reason.replace("#", "\ue000")
    match = kunit.TEST_RESULT.fullmatch(normalized)
    if not match or len(match[2]) > 10:
        return None
    number = int(match[2])
    test = kunit.Test()
    lines = kunit.LineStream(iter(((line, normalized),)))
    if not kunit.parse_test_result(lines, test, number, null_printer):
        return None
    return match[1], number, name, reason, _KUNIT_STATUS[test.status], detail


@dataclass
class _Level:
    first_leaf: int
    first_parent: int
    start: int
    plan_line: int | None = None
    expected: int | None = None
    seen: int = 0
    wrapper: tuple[str, int] | None = None


class _Children:
    """A wrapper prints its verdict *after* its children's prefixed output."""

    def __init__(self, key: str, entry: dict, base_indent: int = 1):
        self.entry = entry
        self.subs = entry["subs"]
        self.parents = entry.get("parents", [])
        self.detailed = "parents" in entry
        self.key = key
        self.levels: dict[int, _Level] = {}
        self.base_indent = base_indent
        self.indent_width = None
        self.banner = None
        self.pending_wrapper = None
        self.wrapper_names = Counter()

    def flag(self, name: str) -> None:
        flags = self.entry["flags"]
        if name not in flags:
            flags.append(name)

    def _bad(self, line: int, message: str) -> None:
        self.flag("malformed_inner_plan")
        if self.detailed:
            self.entry["warnings"].append(f"line {line}: {message}")

    def _check(self, plan: _Level) -> None:
        if plan.expected is None:
            self._bad(plan.start, "missing inner plan")
        elif plan.expected != plan.seen:
            self._bad(
                plan.plan_line or plan.start,
                f"inner plan {plan.expected}, saw {plan.seen} results",
            )

    def _prefix(self, block: _Level, name: str) -> None:
        for rows, first in ((self.subs, block.first_leaf), (self.parents, block.first_parent)):
            for i in range(first, len(rows)):
                sub = rows[i]
                if not self.detailed:
                    sub["name"] = name + " / " + sub["name"]
                elif name:
                    sub["path"].insert(0, name)
                    sub["name"] = " / ".join(sub["path"])
                else:
                    sub.update(ambiguous=True, unresolved_path=True)

    def _orphan(self, block: _Level, *, restart_line: int | None = None) -> None:
        if restart_line is None:
            self._bad(block.start, "missing inner parent verdict")
        else:
            self._bad(restart_line, "nested TAP restarted before parent verdict")
        if block.wrapper:
            name, line = block.wrapper
            self._prefix(block, name)
            for rows, first in ((self.subs, block.first_leaf), (self.parents, block.first_parent)):
                for i in range(first, len(rows)):
                    row = rows[i]
                    if not row.get("unresolved_path"):
                        source = "parent_identity_source" if row.get("identity_source") else "identity_source"
                        row[source] = "wrapper_start"
                        row["identity_line"] = line
        else:
            self._prefix(block, "")

    def _wrapper_banner(self, prefix: str, body: str, line: int) -> None:
        # run_vmtests.sh frames a command with matching separators. Older
        # BusyBox tr leaves an exactly reproducible non-dash separator.
        if prefix == "# # " and (re.fullmatch(r"-{3,}", body) or compat.busybox_separator(body)):
            if self.banner and self.banner[0] == body and self.banner[1]:
                if child := self.close(1):
                    self._orphan(child)
                self.pending_wrapper = self.banner[1]
                self.wrapper_names[self.pending_wrapper[0]] += 1
                self.banner = None
            else:
                self.banner = (body, None)
        elif prefix == "# # " and self.banner and self.banner[1] is None and body.startswith("running "):
            command = body.removeprefix("running ")
            # Match run_vmtests.sh pretty_name(), preserving all arguments.
            name = re.sub(r"^(?:bash )?\./", "", command)
            valid = re.fullmatch(r"-{3,}", self.banner[0]) or compat.busybox_separator(self.banner[0], body)
            self.banner = (self.banner[0], (name, line)) if name and valid else None
        else:
            self.banner = None

    def close(self, depth: int = 0) -> _Level | None:
        """Close deeper plans. Return the block awaiting its parent verdict."""
        plan = None
        while self.levels and next(reversed(self.levels)) > depth:
            level, plan = self.levels.popitem()
            self._check(plan)
            if level > depth + 1:
                if self.detailed:
                    self._orphan(plan)
                else:
                    self._bad(plan.start, "missing inner parent verdict")
        if self.detailed and depth == 0:
            self.pending_wrapper = None
            self.banner = None
            repeated = {name for name, count in self.wrapper_names.items() if count > 1}
            if repeated:
                for rows in (self.subs, self.parents):
                    for sub in rows:
                        if sub["path"] and sub["path"][0] in repeated:
                            sub["ambiguous"] = True
        return plan

    def loss(self, line: int) -> None:
        self.pending_wrapper = None
        self.banner = None
        self.entry["warnings"].append(f"line {line}: omitted or truncated output")
        if child := self.close(1):
            self._prefix(child, "")

    def _depth(self, prefix: str, header: bool) -> int:
        hashes = prefix.count("#")
        if self.detailed:
            # Exclude one separator per hash (three spaces on duration output).
            # The first indented TAP line distinguishes standard two-space
            # nesting from the older four-space convention.
            extra = prefix.count(" ") - (self.base_indent + hashes - 1)
            if header and hashes == 1 and extra <= 0:
                self.indent_width = None
            elif self.indent_width is None and extra >= 2:
                self.indent_width = 2 if extra % 4 == 2 else 4
            if self.indent_width == 2 or self.base_indent != 1:
                return hashes + max(0, extra) // (self.indent_width or 4)
        # Legacy display names are also used to validate sealed reviews.
        return hashes + prefix.count("    ")

    def feed(self, text: str, line: int) -> None:
        prefix = _PREFIX.match(text)
        if not prefix:
            return
        body = text[prefix.end() :]
        self._coverage(body)
        if self.detailed:
            self._wrapper_banner(prefix[0], body, line)
        # ksft_exit_fail() may emit a bailout after a complete plan.
        if body.startswith("Bail out!"):
            if self.detailed:
                self.entry["warnings"].append(f"line {line}: {body[:120]}")
            return
        if not _TAP_LIKE.match(body):
            return
        header = bool(kunit.KTAP_START.fullmatch(body) or kunit.TAP_START.fullmatch(body))
        depth = self._depth(prefix[0], header)
        child = self.close(depth)
        result = _inner_verdict(body, line, allow_unnamed=self.detailed)
        if self.detailed and child and not result:
            self._orphan(child)
        block = child
        if header and depth in self.levels:
            block = self.levels.pop(depth)
            self._check(block)
            if self.detailed and depth > 1 and block.seen:
                self._orphan(block, restart_line=line)
                block = None
        if depth not in self.levels:
            self.levels[depth] = (
                _Level(block.first_leaf, block.first_parent, block.start)
                if block
                else _Level(len(self.subs), len(self.parents), line)
            )
            if self.detailed and depth == 2:
                self.levels[depth].wrapper = self.pending_wrapper
        self.pending_wrapper = None
        plan = self.levels[depth]
        if header:
            return
        if declaration := kunit.TEST_PLAN.match(body):
            comment = _PLAN_COMMENT.fullmatch(body, declaration.end())
            if comment and len(declaration[1]) <= 10:
                if plan.expected is not None:
                    self._bad(line, "duplicate inner plan")
                plan.plan_line = line
                plan.expected = int(declaration[1])
                if plan.expected == 0:
                    skip = _status("ok", comment[1] or "") == "SKIP"
                    self.flag("hidden_skip" if skip else "empty")
                return
        if not result:
            self._bad(line, f"malformed inner TAP: {body[:120]}")
            return
        kind, number, name, reason, default, detail = result
        plan.seen += 1
        if number != plan.seen:
            self._bad(line, f"inner number {number}, expected {plan.seen}")
        self._record(kind, name, reason, default, detail, child, depth, line)

    def _record(self, kind, name, reason, default, detail, child, depth, line):
        identity_source = None
        if not name and reason:
            if not self.detailed:
                # Preserve legacy names used by sealed review citations.
                match = re.match(r"(?:SKIP|XFAIL|XPASS|ERROR|TODO)\s+(.+)", reason, re.IGNORECASE)
                if match:
                    name = match[1]
            elif child is None:
                wrapper = self.levels[depth].wrapper
                name = compat.directive_identity(self.key, reason, depth, wrapper[0] if wrapper else None)
                if name:
                    identity_source = "skip_payload" if reason.startswith("SKIP ") else "directive_payload"
        status = _status(kind, reason, default)
        if status == "SKIP":
            self.flag("hidden_skip")
        if not name or name == "-":
            if not reason or not self.detailed:
                self._bad(line, "unnamed inner result")
            if not self.detailed:
                return
            name = ""
        name = name.strip()
        row = {"name": name, "status": status, "line": line, "reason": reason}
        if self.detailed:
            row.update(
                path=[name] if name else [],
                start=child.start if child else line,
                raw=kind,
            )
            if identity_source:
                row["identity_source"] = identity_source
            if not name:
                row["unnamed"] = True
            if not name or _LOSS.search(detail):
                row.update(ambiguous=True, unresolved_path=True)
        if child and (self.detailed or child.first_leaf < len(self.subs)):
            conflict = child.wrapper and name != child.wrapper[0]
            if conflict:
                self._bad(line, "wrapper start/verdict name mismatch")
            self._prefix(child, "" if row.get("unresolved_path") or conflict else name)
            if self.detailed:
                self.parents.append(row)
        else:
            self.subs.append(row)

    def _coverage(self, body: str) -> None:
        if re.match(r"(?:SKIP\b|\[SKIP\])", body, re.IGNORECASE):
            self.flag("hidden_skip")
        elif body.startswith("Totals:"):
            counts = dict(re.findall(r"(\w+):\s*([0-9]{1,10})\b", body))
            if int(counts.get("skip", "0")):
                self.flag("hidden_skip")
            elif {"pass", "fail", "skip"} <= counts.keys() and not any(map(int, counts.values())):
                self.flag("empty")


class _Manifest:
    """Index only declared identities. Never choose between colliding aliases."""

    def __init__(self, planned: list[str], issues: list[str], detailed: bool):
        self.issues = issues
        self.detailed = detailed
        self.planned = planned
        self.entries: dict[str, dict] = {}
        self.aliases: dict[str, set[str]] = {}
        for key in planned:
            if key in self.entries:
                issues.append(f"duplicate planned ID {key}")
                continue
            self.entries[key] = {
                "status": "NOT_STARTED",
                "line": None,
                "start": None,
                "reason": "",
                "subs": [],
                "flags": [],
            }
            if detailed:
                self.entries[key].update(parents=[], verdicts=[], warnings=[])
            path = key.replace(":", "/", 1)
            for label in (key, path, path.rsplit("/", 1)[-1]):
                self.aliases.setdefault(label, set()).add(key)

    def resolve(self, label: str, line: int) -> str | None:
        if official := _OFFICIAL.fullmatch(label):
            label = ":".join(official.groups())
        matches = self.aliases.get(label, set())
        if len(matches) == 1:
            return next(iter(matches))
        problem = "ambiguous" if matches else "unplanned"
        self.issues.append(f"line {line}: {problem} entry {label}")
        return None

    def verdict(
        self, result: re.Match, line: int, ordinal: int, started: str | None
    ) -> tuple[str, dict] | None:
        kind, _, detail = result.groups()
        name, _, reason = detail.partition(" #")
        if started == "" and "/" not in name and ":" not in name:
            self.issues.append(f"line {line}: unqualified verdict after unplanned start")
            return
        key = self.resolve(name.strip(), line)
        if key is None:
            return
        if started and started != key:
            self.issues.append(f"line {line}: start/verdict mismatch: {started} vs {key}")
        if 1 <= ordinal <= len(self.planned) and self.planned[ordinal - 1] != key:
            self.issues.append(f"line {line}: unexpected entry order for {key}")
        row = self.entries[key]
        reason = reason.strip()
        status = _status(kind, reason)
        if self.detailed:
            row["verdicts"].append({"line": line, "raw": kind, "reason": reason, "status": status})
        if row["line"] is not None:
            if "ambiguous_top" not in row["flags"]:
                row["flags"].append("ambiguous_top")
            self.issues.append(f"line {line}: duplicate verdict for {key}")
            return
        row.update(status=status, line=line, reason=reason)
        if started is None and not name.startswith("selftests:"):
            return key, row
        return None

    def finish(self, total: int) -> dict:
        if total != len(self.planned):
            self.issues.append(f"saw {total} top results for {len(self.planned)} planned entries")
        for key, row in self.entries.items():
            if self.detailed:
                groups = row["subs"], row["parents"]
                paths = Counter(
                    tuple(s["path"])
                    for items in groups
                    for s in items
                    if not s.get("unresolved_path")
                )
                repeated_parents = {
                    tuple(p["path"])
                    for p in row["parents"]
                    if not p.get("unresolved_path") and paths[tuple(p["path"])] > 1
                }
                for items in groups:
                    for sub in items:
                        path = tuple(sub["path"])
                        if paths[path] > 1 or (
                            repeated_parents
                            and any(path[:i] in repeated_parents for i in range(1, len(path)))
                        ):
                            sub["ambiguous"] = True
                ambiguous = any(s.get("ambiguous") for s in row["subs"])
            else:
                ambiguous = len({sub["name"] for sub in row["subs"]}) != len(row["subs"])
            if ambiguous:
                row["flags"].append("ambiguous_subtests")
            if self.detailed and len(row["verdicts"]) > 1:
                row["ambiguous_top"] = [v["line"] for v in row["verdicts"]]
                row.update(status="NO_RESULT", line=None, reason="")
                continue
            if row["status"] == "SKIP" and "hidden_skip" in row["flags"]:
                row["flags"].remove("hidden_skip")
            if row["line"] is None:
                where = f"line {row['start']}: " if self.detailed and row["start"] else ""
                self.issues.append(f"{where}missing verdict for {key}: {row['status']}")
        return {"entries": self.entries, "issues": self.issues}


def parse(
    lines: Iterable[str],
    planned: list[str],
    *,
    done: str | None = None,
    detailed: bool = False,
) -> dict:
    """Read decoded serial lines once, in order, without changing the evidence.

    Every planned ID is returned, including interrupted and never-started entries.
    Top-level integrity problems go to issues. Nested coverage and plan warnings
    are entry flags, not substitutes for a runner verdict. Lines are 1-based.

    Detailed entries include line-specific warnings, all top verdicts, and
    intermediate parents separate from subs. Match only non-ambiguous paths,
    never display names. unresolved_path distinguishes missing identity from
    repeated complete paths. start..line is the observed block through its
    verdict; raw is the TAP token before applying directives. ambiguous_top
    lists all conflicting lines; such entries have no selected verdict.
    """
    issues: list[str] = []
    manifest = _Manifest(planned, issues, detailed)
    active = None  # None: no start; empty string: unknown or ambiguous start.
    children = None
    previous = None
    top = _TopPlan()
    total = 0
    header = False
    closed = False
    for line, raw in enumerate(lines, 1):
        text = _ANSI.sub("", raw).replace("\r", "").rstrip()
        if done is not None and text == done:
            closed = True
            continue
        if closed:
            if _TAP_LIKE.match(text) or _START.match(text) or (
                (prefix := _PREFIX.match(text))
                and _inner_verdict(text[prefix.end() :], line, allow_unnamed=True)
            ):
                issues.append(f"line {line}: TAP after completion marker")
            continue
        # Older wrappers print the verdict first, then a duration and details.
        # Never attribute arbitrary comments to the most recent verdict.
        if active is None and (duration := _DURATION.match(text)):
            if previous:
                children = _Children(*previous, base_indent=duration[1].count(" "))
            elif children:
                issues.append(f"line {line}: orphan duration block")
                children.close()
                children = None
        previous = None
        if _LOSS.search(text):
            issues.append(f"line {line}: omitted or truncated output")
            if detailed and children:
                children.loss(line)
        start = _START.match(text)
        version = _HEADER.fullmatch(text)
        if children and (start or version):
            if active:
                issues.append(f"line {line}: interrupted entry {active}")
            children.close()
            children = None
        if version:
            if header or top.expected is not None or top.seen:
                top.check(issues)
            header = True
            active = None
            size = top.seen if top.expected is None else top.expected
            top = _TopPlan(line, top.offset + size)
        elif plan := _PLAN.fullmatch(text):
            if top.expected is not None:
                issues.append(f"line {line}: duplicate top plan")
            top.start = line
            top.expected = int(plan[1])
            top.trailing = bool(top.seen)
        elif start:
            active = manifest.resolve(start[1], line) or ""
            if not active:
                continue
            row = manifest.entries[active]
            if row["status"] != "NOT_STARTED":
                issues.append(f"line {line}: duplicate start for {active}")
                continue
            row.update(start=line, status="NO_RESULT")
            children = _Children(active, row)
        elif text.startswith("#") and children:
            children.feed(text, line)
        elif result := _RESULT.fullmatch(text):
            if children:
                children.close()
                children = None
            if top.trailing:
                issues.append(f"line {top.start}: misplaced top plan before result on line {line}")
                top.trailing = False
            total += 1
            top.seen += 1
            number = int(result[2])
            expected = top.last_number + 1
            if number != expected:
                issues.append(f"line {line}: top number {number}, expected {expected}")
            top.last_number = number
            previous = manifest.verdict(result, line, top.offset + number, active)
            active = None
        elif _TAP_LIKE.match(text):
            issues.append(f"line {line}: malformed or aborted top TAP: {text[:120]}")
    if children:
        children.close()
    top.check(issues)
    return manifest.finish(total)
