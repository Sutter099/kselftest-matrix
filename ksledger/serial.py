"""Parse kselftest stdio runner TAP without modifying the serial evidence."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_OFFICIAL = re.compile(r"selftests:\s*([^:\s]+):\s*(\S+)")
_PLAN = re.compile(r"1\.\.([0-9]{1,10})(?:\s+#\s*(.*))?")
_RESULT = re.compile(r"(not ok|ok)\s+([0-9]{1,10})\s+(?:-\s+)?(.+)")
_TAP_LIKE = re.compile(r"(?:(?:not )?ok\b|\d+\.\.|K?TAP version\b|Bail out!)")
_LOSS = re.compile(
    r"\b(?:(?:lines?|bytes?) omitted|omitted \d+ (?:lines?|bytes?)|lines skipped: \d+|"
    r"(?:output|log) truncated|truncated output)\b|\[(?:truncated|omitted)\]",
    re.IGNORECASE,
)
_HEADER = re.compile(r"K?TAP version [0-9]+")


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


def _status(kind: str, reason: str) -> str:
    directive = reason.upper()
    if re.match(r"(?:SKIP\s+)?TIMEOUT\b", directive):
        return "TIMEOUT"
    if re.match(r"EXIT(?:\s*=\s*|\s+)4\b", directive):
        return "SKIP"
    if match := re.match(r"(SKIP|XFAIL|XPASS|ERROR|TODO)\b", directive):
        if match[1] == "TODO":
            return "XPASS" if kind == "ok" else "XFAIL"
        return match[1]
    return "PASS" if kind == "ok" else "FAIL"


@dataclass
class _Level:
    first_leaf: int
    expected: int | None = None
    seen: int = 0


class _Children:
    """A wrapper prints its verdict *after* its children's prefixed output."""

    def __init__(self, entry: dict):
        self.entry = entry
        self.subs = entry["subs"]
        self.levels: dict[int, _Level] = {}

    def flag(self, name: str) -> None:
        flags = self.entry["flags"]
        if name not in flags:
            flags.append(name)

    def close(self, depth: int = 0) -> int:
        """Close deeper plans. Return the first leaf awaiting its parent name."""
        first = len(self.subs)
        while self.levels and next(reversed(self.levels)) > depth:
            level, plan = self.levels.popitem()
            if plan.expected != plan.seen or level > depth + 1:
                self.flag("malformed_inner_plan")
            first = plan.first_leaf
        return first

    def feed(self, text: str, line: int) -> None:
        prefix = re.match(r"(?:#\s*)+", text)
        if not prefix:
            return
        # KTAP may use four-space indentation instead of another hash.
        depth = prefix[0].count("#") + prefix[0].count("    ")
        body = text[prefix.end() :]
        self._coverage(body)
        # ksft_exit_fail() may emit a bailout after a complete plan.
        if body.startswith("Bail out!") or not _TAP_LIKE.match(body):
            return
        first = self.close(depth)
        if _HEADER.fullmatch(body):
            if depth in self.levels:
                previous = self.levels[depth]
                first = previous.first_leaf
                if previous.seen != previous.expected:
                    self.flag("malformed_inner_plan")
            self.levels[depth] = _Level(first)
            return
        plan = self.levels.setdefault(depth, _Level(first))
        if declaration := _PLAN.fullmatch(body):
            if plan.expected is not None:
                self.flag("malformed_inner_plan")
            plan.expected = int(declaration[1])
            if plan.expected == 0:
                skip = _status("ok", declaration[2] or "") == "SKIP"
                self.flag("hidden_skip" if skip else "empty")
            return
        if not (result := _RESULT.fullmatch(body)):
            self.flag("malformed_inner_plan")
            return
        kind, number, detail = result.groups()
        plan.seen += 1
        if int(number) != plan.seen:
            self.flag("malformed_inner_plan")
        self._record(kind, detail, first, line)

    def _record(self, kind: str, detail: str, first: int, line: int) -> None:
        name, *comments = re.split(r"\s+#(?!\d)", detail, maxsplit=1)
        reason = comments[0].strip() if comments else ""
        if detail.startswith("#"):
            # ksft_test_result_skip() puts the directive before the description.
            reason = detail[1:].strip()
            match = re.match(r"(?:SKIP|XFAIL|XPASS|ERROR|TODO)\s+(.+)", reason, re.IGNORECASE)
            name = match[1] if match else ""
        status = _status(kind, reason)
        if status == "SKIP":
            self.flag("hidden_skip")
        if not name or name == "-":
            self.flag("malformed_inner_plan")
            return
        if first < len(self.subs):
            for sub in self.subs[first:]:
                sub["name"] = name.strip() + " / " + sub["name"]
        else:
            self.subs.append(
                {"name": name.strip(), "status": status, "line": line, "reason": reason}
            )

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

    def __init__(self, planned: list[str], issues: list[str]):
        self.issues = issues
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
    ) -> dict | None:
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
        if row["line"] is not None:
            self.issues.append(f"line {line}: duplicate verdict for {key}")
            return
        row.update(status=_status(kind, reason.strip()), line=line, reason=reason.strip())
        if started is None and not name.startswith("selftests:"):
            return row
        return None

    def finish(self, total: int) -> dict:
        if total != len(self.planned):
            self.issues.append(f"saw {total} top results for {len(self.planned)} planned entries")
        for key, row in self.entries.items():
            if len({sub["name"] for sub in row["subs"]}) != len(row["subs"]):
                row["flags"].append("ambiguous_subtests")
            if row["status"] == "SKIP" and "hidden_skip" in row["flags"]:
                row["flags"].remove("hidden_skip")
            if row["line"] is None:
                self.issues.append(f"missing verdict for {key}: {row['status']}")
        return {"entries": self.entries, "issues": self.issues}


def parse(lines: Iterable[str], planned: list[str], *, done: str | None = None) -> dict:
    """Read decoded serial lines once, in order, without changing the evidence.

    Every planned ID is returned, including interrupted and never-started entries.
    Top-level integrity problems go to issues. Nested coverage and plan warnings
    are entry flags, not substitutes for a runner verdict. Lines are 1-based.
    """
    issues: list[str] = []
    manifest = _Manifest(planned, issues)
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
        elif closed and (_TAP_LIKE.match(text) or re.match(r"#\s*selftests:", text)):
            issues.append(f"line {line}: TAP after completion marker")
        # Older wrappers print the verdict first, then a duration and details.
        # Never attribute arbitrary comments to the most recent verdict.
        if active is None and re.match(r"#\s+duration\s+\d+s\b", text):
            if previous:
                children = _Children(previous)
            elif children:
                issues.append(f"line {line}: orphan duration block")
                children.close()
                children = None
        previous = None
        if _LOSS.search(text):
            issues.append(f"line {line}: omitted or truncated output")
        start = re.match(r"#\s*(selftests:.*)", text)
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
            children = _Children(row)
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
