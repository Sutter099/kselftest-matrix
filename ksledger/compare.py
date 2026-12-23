"""Compare observed identities; never infer transitions from aggregate counts."""

from collections import Counter, defaultdict

MISSING = {"CONFIG_UNMET", "NOT_STARTED", "NO_RESULT"}


def counts(items):
    return dict(Counter(i["status"] for i in items))


def category(a, b):
    if not a or not b:
        return "one_side"
    if a in MISSING or b in MISSING:
        return "missing"
    if a == b:
        return "unchanged"
    if a == "SKIP":
        return "coverage" if b == "PASS" else "newly_exercised"
    if b == "SKIP":
        return "lost_coverage" if a == "PASS" else "now_skipped"
    if b == "PASS":
        return "recovered"
    if a == "PASS":
        return "regression_candidate"
    return "changed"


def index(entry):
    rows = defaultdict(list)
    for item in entry["subs"]:
        rows[item["name"]].append(item)
    return rows


def audit(base, head, delta=None):
    """Cited is not proven. A target-level intention never clears a subtest."""
    delta = compare(base, head) if delta is None else delta
    citations = defaultdict(list)
    for n in head["reviews"]:
        if n["confidence"] in ("observed", "controlled"):
            citations[n["entry"], n.get("sub")].append(n["id"])
    pending, cited = [], []
    for row in delta["rows"]:
        if row["category"] in ("ambiguous", "missing", "one_side", "reason_changed"):
            continue
        refs = citations[row["entry"], row["name"]]
        (cited if refs else pending).append(dict(row, citations=refs))
    return {
        "base": base["id"],
        "head": head["id"],
        "pending": pending,
        "cited": cited,
        "unexplained_config": head["unexplained_config"],
        "flag_changes": delta["flag_changes"],
        "warnings": delta["warnings"],
        "issues": base["issues"] + head["issues"],
    }


def compare(base, head) -> dict:
    a, b = base["entries"], head["entries"]
    rows, warnings, shared, unique = [], [], [], []
    flag_changes = {}
    changes = {"entries": Counter(), "subs": Counter()}
    env = {
        k: [base["env"].get(k), head["env"].get(k)]
        for k in sorted(base["env"].keys() | head["env"].keys())
        if base["env"].get(k) != head["env"].get(k)
    }
    if head["base"] != base["id"]:
        warnings.append("Not the registered comparison; the target's notes do not cover all intervening changes.")
    if not (base["complete"] and head["complete"]):
        warnings.append("At least one attempt is incomplete. Observed differences are not a complete validation.")
    fields = [
        k for k in ("platform", "profile", "version", "actual_config_sha256") if base[k] != head[k]
    ]
    if fields or env:
        warnings.append("Inputs changed; no single cause can be inferred: " + ", ".join(fields + list(env)))
    if base["env"]["tests"] != head["env"]["tests"]:
        warnings.append("The test package changed. Check test semantics before attributing changes to the kernel.")
    if base["installed"] != head["installed"]:
        warnings.append("The installed inventory changed. Review additions and removals separately.")

    def add(key, name, left, right, ambiguous=False):
        old, new = left.get("status"), right.get("status")
        kind = "ambiguous" if ambiguous else category(old, new)
        if kind not in {"ambiguous", "one_side", "missing"}:
            if name is None:
                shared.append(key)
            else:
                unique.append((left, right))
            if kind != "unchanged":
                changes["entries" if name is None else "subs"][old + "→" + new] += 1
            elif left["reason"] != right["reason"]:
                kind = "reason_changed"
            else:
                return
        rows.append(
            {
                "entry": key,
                "name": name,
                "before": old,
                "after": new,
                "category": kind,
                "lines": [left.get("line"), right.get("line")],
                "reasons": [left.get("reason"), right.get("reason")],
            }
        )

    for key in dict.fromkeys([*a, *b]):
        add(key, None, a.get(key, {}), b.get(key, {}))
        if key not in a or key not in b:
            continue
        if sorted(a[key]["flags"]) != sorted(b[key]["flags"]):
            flag_changes[key] = [a[key]["flags"], b[key]["flags"]]
        x, y = index(a[key]), index(b[key])
        for name in dict.fromkeys([*x, *y]):
            ambiguous = not name or len(x[name]) > 1 or len(y[name]) > 1
            add(
                key,
                name,
                x[name][0] if len(x[name]) == 1 else {},
                y[name][0] if len(y[name]) == 1 else {},
                ambiguous,
            )
    return dict(
        base=base["id"],
        head=head["id"],
        base_run=base["id"],
        head_run=head["id"],
        paired=len(shared),
        paired_subs=len(unique),
        matched_counts=[counts(items[k] for k in shared) for items in (a, b)],
        matched_sub_counts=[counts(pair[i] for pair in unique) for i in (0, 1)],
        rows=rows,
        warnings=warnings,
        env=env,
        flag_changes=flag_changes,
        **changes,
    )


def collection_history(runs):
    """Index scheduled collections, not the union of the installed inventories."""
    tracks = defaultdict(list)
    scoped = {}
    for run in runs:
        groups = defaultdict(dict)
        inventory = defaultdict(list)
        for key in run["installed"]:
            inventory[key.partition(":")[0]].append(key)
        for key, entry in run["entries"].items():
            groups[key.partition(":")[0]][key] = entry
        for col, entries in groups.items():
            view = {**run, "entries": entries, "installed": inventory[col]}
            scoped[run["id"], col] = view
            base = scoped.get((run["base"], col))
            delta = compare(base, view) if base else None
            tracks[col].append(
                {
                    "id": run["id"],
                    "base": run["base"],
                    "complete": run["complete"],
                    "qualified": bool(
                        base
                        and delta is not None
                        and (delta["paired"] or delta["paired_subs"])
                        and base["complete"]
                        and run["complete"]
                        and base["platform"] == run["platform"]
                        and base["profile"] == run["profile"]
                        and base["env"]["tests"] == run["env"]["tests"]
                    ),
                    "installed": len(inventory[col]),
                    "scheduled": len(entries),
                    "entries": counts(entries.values()),
                    "subs": counts(s for row in entries.values() for s in row["subs"]),
                    "delta": delta,
                }
            )
    return dict(tracks)
