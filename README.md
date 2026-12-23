# kselftest-matrix

`ksledger` records one experiment per ID. It parses verdicts from raw serial bytes,
not from the previous dashboard. The [historical matrix](KSELFTEST_DASHBOARD.md)
remains a separate report; its numbers are not imported as observations.

[RV64 QEMU results by collection](experiments/rv64-6af40ed0/SUMMARY.md) · [Replay the RV64 report](experiments/rv64-6af40ed0/README.md)

## Attempt overview and fixed-baseline audit

Linux, Python 3.12+, standard library. From this checkout, rebuild an existing
archive **without** running a guest, an agent, or any command in a manifest:

```sh
python3 -B -m ksledger --root ledger report
```

Open `ledger/site/index.html` directly. `report` is the single HTML generator;
`site/` is an atomically replaced snapshot. `recipe`, `capture`, `ingest` and
`annotate` automatically publish the same report after recording their evidence.
The old `ksledger build` command has been removed, not aliased. Independent
knowledge-base tools such as `tools/build_all.py` are unchanged.

`--baseline ID` is optional: by default the audit uses the earliest eligible
complete full run. Archives containing only targeted or incomplete attempts
still render, with no fixed-baseline audit. To try the whole flow offline, use a
fresh path. These four attempts are **synthetic**: full A, collection B, full C
derived from B but compared to A, failed build D.

```sh
python3 -B examples/fixture.py ledger/demo
python3 -B -m ksledger --root ledger/demo report --baseline A
python3 -B -m ksledger --root ledger/demo verify --baseline A
```

[Recipe and adapter contract](docs/recipe.md) explains the existing guest
runner interface, required artifacts, config requests and failure handling.
A CI job can persist `runs/` and optional `reviews/`, pin its receipt separately,
then publish the dereferenced `site/` directory as a private artifact:

```sh
set -eu
rc=0
python3 -B -m ksledger --root ledger recipe "$RECIPE" --timeout 3600 -- "$ADAPTER" || rc=$?
case "$rc" in 0|2) ;; *) exit "$rc" ;; esac
python3 -B -S -m ksledger --root ledger verify
exit "$rc"
```

Upload artifacts even on failure. A successful capture means completeness,
not passing tests. There is one verification interface: `verify --site PATH
--head RECEIPT` compares a published copy byte-for-byte with a fresh replay and
checks the archive head. Pass the same `--baseline ID` to `report` and `verify`
when overriding automatic baseline selection; it changes the audit, not the
generator or publication directory. The head is a checksum, not authentication.
Review raw logs, patches, recipes, paths and configs for sensitive data before
sharing. No automatic redaction.

### Audit data contract

- `overview.json` (`ksledger.overview/2`) lists **every archived attempt** in
  `trend`, in archive order, including repeated kernel versions, targeted runs,
  and failed captures. `runs[ID]` records the kernel version, scope, counts,
  evidence status, and that attempt's own denominator: all installed entries
  for a full run or only scheduled entries for a targeted run. The percentage
  (`pass_rate`) is observed PASS divided by that denominator. SKIP and other
  statuses stay in the denominator; missing or ambiguous verdicts never shrink
  it. No usable entry verdicts means `null` (N/A), not a measured 0%. The chart
  (`trend.svg` and its clickable inline copy) distinguishes full versus targeted
  and complete versus incomplete evidence. Inventory, platform, profile, and
  test package changes do not remove an attempt. Lower rates stay visible;
  rates across different setups are descriptive, not like-for-like gains.
  The collection count table uses `collection_run`: the latest complete full
  attempt, whether or not it matches the baseline, or the latest archived attempt
  when no complete full run exists. In the latter case, only that attempt's
  selected entries are counted, never a union of targeted attempts. Status names
  are column headers and all counts remain numeric. `latest_complete_full` is
  `null` when unavailable.
- `fixed_baseline` is the secondary audit. An explicit `--baseline` must name an
  eligible complete full run; when omitted, the earliest such run is selected.
  If none exists, `fixed_baseline` is `null`: attempt rates, collection results
  and observed evidence remain available without claiming a fixed-cohort gain.
  Only complete full attempts at or after the baseline with matching platform,
  profile, test package and installed registration IDs enter the audit trend.
  Its `runs` map retains exclusion reasons and fixed-cohort counts. Neither view
  adds nested verdicts to entry counts. Inner plan warnings are reported
  separately and do not replace the official entry verdict.
- `runs/ID/results.json` is derived in the **site**, never in the archive.
  It records actual observations, fixed entries and 1-based source ranges.
  `OUT_OF_SCOPE` means not selected in a targeted run. `UNOBSERVED` means no
  usable verdict, including a silent child under a skipped parent. No guessing
  that a binary was absent. `AMBIGUOUS` retains individual observations without
  pairing them. Catalog paths absent in a given run are resolved by the same
  scope rule for both views. Unchanged cases have full history.
  Case pages start with counts and serial links for the newest attempt that
  selected the entry. An unrelated later attempt does not replace those results.
  If the selected attempt has no usable verdict for the case, the page says so
  instead of substituting older evidence. Entry verdicts and observed leaf
  verdicts are counted separately; no child is inferred from a parent status.
- Results without a stable child name or complete parent path remain run-local
  observations (`observed_run`, `identity_issue`), not independent historical
  tests. The run, entry, collection and test-index pages list their actual verdicts,
  diagnostics and serial links under **Unresolved observations**. Comparisons
  list their IDs in `unpaired` instead of manufacturing cross-run missing results.
  An unnamed PASS or SKIP is still an observed verdict, not an unknown outcome.
- `diffs/BASE/HEAD/diff.json` is the shared index for run and case links. Only
  registered comparisons and the explicit baseline-to-latest summary are built.
  Each row carries both run IDs, both observations, a reference and comparability.
  `config_diff` is null for unavailable evidence. Case IDs use exact collection,
  percent-encoded program and path components. Ordinals are not keys. Changed
  definitions are not evidence of recovery; keep suite identifiers honest.
- `fixed_baseline.runs[ID].local_gains` lists comparable targeted transitions to PASS. `pending` means
  no matching PASS at the same level in a comparable full **descendant** via
  `parent_run_id`; `confirmed_by` identifies the first such observation, not
  proof of patch causality. No ancestry is inferred for legacy archives.
- Supported: numbered kselftest TAP with registration labels, runner-prefixed
  nested TAP/KTAP and the known duration-block wrapper. The completion marker
  closes the stream: late verdicts and guest bindings are not used. A child with
  an unresolved or duplicate parent path is not paired across runs. Unknown
  framing, unprefixed nested suites, interleaved or torn serial lines, suppressed
  output, dynamic names and renames cannot be reliably reconstructed. Inspect
  issues, flags, missing paths and the original lines. Do not infer hidden
  children from totals. Never treat a coverage unlock as a kernel fix.
- For a complete `run_vmtests.sh` `running <command>` banner, a captured start
  identifies the wrapper even when timeout prevents its final verdict. Observed
  children keep that parent path and cite the banner as `wrapper_start` evidence.
  This does not supply a parent verdict, fill missing children, or make an
  incomplete run complete. Arguments remain part of the wrapper identity;
  repeated commands, conflicting closing names and explicit log loss remain
  subject to ambiguity checks. Unframed `running` diagnostics are not identities.
  The exact older BusyBox `tr` separator format is supported too; arbitrary
  repeated diagnostics are not accepted as wrapper boundaries.
- Some tests print the exact case name after `# SKIP`. For
  [`riscv:pointer_masking`](https://github.com/torvalds/linux/blob/v6.19/tools/testing/selftests/riscv/abi/pointer_masking.c),
  the PMLEN probe uses the same label in its skip and normal branches. The
  parser pairs those labels, records `identity_source: skip_payload`, and
  preserves the original line. Free-text skip reasons remain unpaired.
- Legacy `alloc_tag:allocinfo_ioctl_test` output uses `# SKIP Skipping <identifier>`
  instead of a standard result name. An entry-scoped compatibility rule recovers
  that identifier only when the result has no name, recording `skip_payload`
  provenance without changing the verdict, reason or source line. Standard named
  PASS, FAIL and SKIP results bypass the rule. Remove its entry from
  `_DIRECTIVE_IDENTITIES` in `ksledger/_serial_compat.py` to retire compatibility;
  no parser-flow or report changes are needed.
  Keep it while replaying old captures: removal makes those old unnamed results
  unpaired again. Never use arbitrary skip reasons or result numbers as identities.
  See the emitter's [skip and normal branches](https://github.com/torvalds/linux/blob/master/tools/testing/selftests/alloc_tag/allocinfo_ioctl_test.c).
- Other documented directive-name formats (cgroup, UDP checksum, vDSO and
  nanosleep) are isolated in the same compatibility module. UFFD, mremap XFAIL
  and khugepaged rules additionally require an already captured matching wrapper
  command via `_WRAPPED_IDENTITIES`. Every rule is independently removable;
  standard named results bypass them. Duplicate names and torn output stay
  ambiguous even when a known name format is recovered.
- Inner verdict, version and plan syntax use Linux's [KUnit parser] at
  `29afed142d64e`. `ksledger` still tracks runner framing, original line
  numbers, plans that overrun or end early, extended kselftest statuses and
  cross-run identities. Outer runner verdicts are unchanged. The pinned Python
  source is included for offline replays; see [its license](ksledger/LICENSE.kunit).

[KUnit parser]: https://github.com/torvalds/linux/blob/29afed142d64e181749214072315c976f8510bd7/tools/testing/kunit/kunit_parser.py

## Read an archive

Linux, Python 3.12+, standard library only. Run from the repository root. The
portable example includes a `ledger/` archive; a source checkout starts empty.
Pass `--root /path/to/archive` **before** the subcommand to change the default.

```sh
python3 -m ksledger report
python3 -m ksledger verify
python3 -m ksledger list
python3 -m ksledger diff A B
python3 -m ksledger audit B
python3 -m ksledger collection riscv
python3 -m ksledger history riscv:v_initval --sub global.v_initval
python3 -m ksledger env 7.4 --manifest-only
```

Open `ledger/site/index.html` locally. Select a collection, entry, then subtest.
The overview lists every attempt's pass rate and scope above the selected
attempt’s collection results. Collection count cells are numeric and retain
status colors. The HTML and its derived exports use English labels; known
legacy display notes are translated in the report only. Raw evidence and
verdict diagnostics retain their original text.
The collection timeline includes only runs that scheduled the collection.
Registered comparisons show intent and matched before/after observations. A
missing baseline observation is not backfilled from the preceding attempt.
The per-run Markdown collection page links to the same history. The CLI returns
all scheduled rounds, including incomplete observations, in archive order.
Each observed verdict links to its raw line. Use `diff BASE HEAD` to compare any
two archived runs, or follow the registered comparison for an intervention.
`env` matches an exact run ID first, then all version prefixes; `--manifest-only`
checks only the matched manifest against its receipt and avoids decompressing
logs. Omit it to replay the archive.

The collection view uses the last **archived**, complete `full` run, not a union
of the best results. Without one, it shows the latest attempt's selected entries
and explicitly discloses the lack of complete full-suite results. Keep independent
platforms/campaigns in separate roots. Full means all installed registrations,
not all upstream tests. Keep the original inventory even for targeted runs. Do
not silently shrink an inventory to clear failures. Completion is separate from
success.

## Build and run from local sources

The common `qemu` workflow builds Linux and its kselftests, prepares a guest,
records a run, and publishes `site/`. It supports **RV64 QEMU virt**; it does not
depend on the archived KernelCI package or an experiment-specific adapter.
Provide a Linux source tree, a BusyBox source tree **or** a ramdisk, and a QEMU
source tree **or** `qemu-system-riscv64` executable:

```sh
python3 -B -m ksledger --root ledger/rv64 qemu \
  --kernel /path/to/linux --busybox /path/to/busybox --qemu /path/to/qemu \
  --id R01
```

To reuse a root filesystem and build only selected collections for a short run:

```sh
python3 -B -m ksledger --root ledger/rv64 qemu \
  --kernel /path/to/linux --ramdisk /path/to/initramfs.cpio.gz \
  --qemu /path/to/qemu-system-riscv64 --id R02 \
  --targets riscv timers --scope riscv:v_initval --timeout 120
python3 -B -m ksledger --root ledger/rv64 verify
```

Without `--targets`, all upstream selftest targets are requested; a build failure
does not silently shrink the suite. `--targets` chooses what to build, while
`--scope` chooses what to run from the installed inventory. `full` means all
entries in that installation, not every possible upstream test. Guest kernel
features and optional utilities can still cause legitimate SKIP results.

- Host requirements: Python 3.12+, GNU make, a RISC-V Linux cross toolchain
  (default `riscv64-linux-gnu-`), and the build dependencies of the selected
  Linux/BusyBox/selftest targets. Building QEMU also requires its configure/Ninja
  dependencies. These host dependencies are not installed automatically.
- Existing configured source trees are built incrementally in place by default.
  Existing configuration is preserved except required guest boot/binding options;
  a fresh tree starts from defconfig. No automatic `mrproper` or source reset.
  Use `--kernel-build`, `--busybox-build`, and `--qemu-build` for explicit output
  directories; Linux and BusyBox require a clean source tree for separate output.
  `--config` and repeatable `--fragment` select kernel configuration inputs.
- Inputs and `build.log` live under `ROOT/inputs/ID` by default (`--workdir`
  overrides the inputs root). Use a fresh ID for every preparation/attempt.
  `--prepare-only` builds the inputs and recipe without launching QEMU. Build
  failures retain their log; no guest results or installed counts are invented.
- Ramdisks must be newc CPIO, optionally gzip-compressed, with a usable `/bin/sh`
  and the basic mount, checksum, gzip and poweroff utilities. The common guest
  init replaces the supplied init. Installed test files are appended as a pinned
  `/ksft` archive; no writable host directory is shared with the guest.
  BusyBox ash is not Bash. Bash-dependent tests require a ramdisk containing real
  Bash; no sh-as-bash substitute is installed, and existing Bash links are preserved.
- QEMU and firmware paths are resolved from the supplied installation/source
  tree and recorded with hashes. `--firmware` overrides OpenSBI discovery.
  `--cpu`, `--smp`, `--memory`, `--jobs`, `--cross-compile`, `--test-timeout` and
  `--timeout` control the execution/build environment. The two timeouts bound
  each test entry and the whole guest respectively, not the source build.
- Use `--compare-to R01` and optionally `--parent-run-id R01` for subsequent
  experiments. The recorder seals the same recipe/serial/config evidence as
  externally supplied adapters, then generates the same report.

The source-build implementation replaces the machine-specific
`rv64-v7.4-rc1/capture/adapter.sh`. Historical sealed manifests retain their
original provenance and can still be replayed without any build tools or VM.

## Record a run

Use a disposable guest. `capture` runs the explicit argv after `--` without a
shell; it does not sandbox that program. Never invoke a guest test suite directly
on the host. The collector must emit the complete serial stream on stdout;
stderr is included. Use `ingest` on an existing unedited capture instead.

Minimal `run.json` for a fresh baseline, with artifact hashes supplied below.
Replace the platform, build and source identities with actual values. Include
`env.command` as an argv array and an ISO 8601 `at` with zone for historical
imports. For live captures the CLI records time, argv, cwd and timeout.

```json
{
  "id": "r001", "scope": "full", "profile": "default",
  "platform": "riscv64 / QEMU virt", "version": "<kernel revision>",
  "bind_guest": true,
  "env": {"toolchain": "<compiler, linker and rootfs build IDs>"},
  "change": {"kind": "baseline", "title": "Stock run",
             "what": "Unmodified installed package", "why": "Establish the reference"}
}
```

```sh
python3 -m ksledger capture run.json --inventory kselftest-list.txt \
  --config final.config --asset kernel=Image --asset ramdisk=initrd.gz \
  --asset tests=test.sha256 --asset firmware=opensbi.bin --timeout 3600 \
  -- ./boot-isolated-guest
```

`./boot-isolated-guest` denotes your own trusted foreground adapter. Hash the
files actually loaded. Keep large immutable images, source trees and toolchains
in an external artifact store with stable locators in `env`; hashes do not
replace them. `test.sha256` should cover the installed runner, helpers, tests
and list. Record modifications as a patch or recipe with `--changes FILE`.

### Guest contract

Use the official runner in direct stdout mode. In a guest with procfs mounted,
`CONFIG_IKCONFIG_PROC=y` and a verified test installation, emit the following
around the actual command. Fail closed if prerequisites or checksums fail.

```sh
set -eu
cd /ksft
sha256sum -c /test.sha256
zcat /proc/config.gz > /tmp/guest.config
printf 'IKCONFIG_SHA256 '
sha256sum /tmp/guest.config
printf 'INSTALLED_BEGIN\n'
./run_kselftest.sh -l
printf 'INSTALLED_END\n'
rc=0
./run_kselftest.sh "$@" </dev/null || rc=$?
printf 'KSELFTEST-RC=%d\n# KSELFTEST-DONE\n' "$rc"
```

For a subset pass `-c riscv` or `-t riscv:v_initval` to the **guest runner**.
Use `scope: targeted` and corresponding `--select riscv` or `--select
riscv:v_initval` on the collector. Repeat `--select` for more entries. It
sets the expected plan in inventory order, never edits the guest command.
Set `profile` to a distinct name for an alternate build. Specify a real `base`,
with these example fields for a configuration experiment:

```json
{
  "id": "r002", "base": "r001", "scope": "targeted", "profile": "vector",
  "requires": {"CONFIG_RISCV_ISA_V": "y"},
  "config_reasons": {"CONFIG_RISCV_ISA_V": "Enable kernel vector state support; CPU V is also required"},
  "change": {
    "kind": "config", "title": "Vector support", "what": "Request CONFIG_RISCV_ISA_V=y",
    "why": "Check whether the feature gate opens on the same V-capable CPU",
    "targets": ["riscv:v_initval"],
    "explanation": {"riscv:v_initval": "Expect the initial vector state check to execute rather than skip"}
  }
}
```

Merge these fields into the new spec and update the version and environment.
For offline import with a populated spec:

```sh
python3 -m ksledger ingest run.json --config final.config --inventory kselftest-list.txt --serial serial.txt
```

The guest digest must match the exact supplied config bytes. Without guest
binding, omit `bind_guest` and disclose the limitation. If a wrapper already
emits a different unique terminal line, set `done` to that line. Never append
one to an old capture. Top verdicts, order, plan and end marker must agree.
No general decoding of private framed transports or `-p` side logs is implied.
Nested output must reach serial. Truncated, unstarted and unobserved are not SKIP.

Exit 0 on a complete recording, even with test failures; 2 on an archived
incomplete recording, including failed capture preflight; 1 on processing
errors. Argument errors also use argparse exit 2; check the JSON run ID. If a
publish is interrupted, inspect `list` and run `report`; do not reuse an ID.

## Evidence and comparison

- `runs/ID/`: exact `serial.txt.gz`, `config.txt`, `manifest.json`, `changes.txt`
  and hash-linked `seal.json`. `reviews/` contains separately sealed citations.
  `annotate NOTE.json` appends a citation without changing a result.
- `site/`: the one regenerated HTML report, plus Markdown, CSV, JSON and plain
  text exports. `README.md` is the Markdown index; `diff-ID.md` compares with the
  registered base. `entries.csv` and `subtests.csv` retain separate entry and
  child observations. These are additional exports, not alternate HTML
  generators. Raw line links open pages of 1,000 lines. Exports also include
  uncompressed logs; publish only to trusted readers. Dereference the `site/`
  symlink when copying it.
- Entry identity is the exact installed `collection:entry`. Subtest identity
  is its full observed name within that entry. Sequence numbers are local.
  Only unique names with observations on both sides can flip. Review renames,
  duplicates, partial plans, changed diagnostics and flags separately. Visible
  leaf verdicts are not added to entry counts; do not infer missing assertions.
- `audit ID` lists paired flips with and without cited target-run observations,
  unresolved config deltas and coverage flags. `diff` includes one-sided rows.
  `SKIP → PASS` is coverage, `FAIL → SKIP` is not recovery. No heuristic proves
  causation. A changed package can change the meaning of the same name.
- `verify` checks receipts, reparses all logs, re-renders the same report and
  compares file sets and bytes, including the extra exports. `verify --site DIR`
  checks a copied snapshot. Save `head` separately and use `verify --head DIGEST`
  to detect tail deletion or replacement. This is not a signature. Pin the tool
  revision too; `ledger.json` records processor hashes. A deliberate parser
  change requires rebuilding with `report`.
- Writes are serialized with a local file lock, including capture. Publish uses
  a symlink swap. Use local Linux storage for the archive. Replays and full
  exports are linear in raw bytes plus report generation; the offline index
  grows with observations. Split large campaigns by platform or release.

## Checks

```sh
python3 -B -m unittest discover -q
python3 -B -m unittest discover -s tools -q
python3 -B tools/verify_integrity.py
```

The last two commands check the original knowledge base, not serial evidence.