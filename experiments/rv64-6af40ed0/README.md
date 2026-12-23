# RV64 QEMU · KernelCI 6af40ed0

[Current collections](SUMMARY.md) · [Entry pairs and line ranges](ENTRIES.md) · [Stop decisions](decisions.json) · [Overview data](overview.json)

## Replay offline

From the repository root, with Python 3.12+ on Linux:

```sh
root=experiments/rv64-6af40ed0
python3 -B -S -m ksledger --root "$root" report --baseline A03
python3 -B -S -m ksledger --root "$root" verify --baseline A03 --head b3a98c03aa956f7669d7de16a3b0efeb13a54bf488eaf1934f1c11d1931770f8
```

Open `site/index.html` under this directory. `report` is the single HTML generator;
`verify` checks the same snapshot, including its additional Markdown and CSV
exports. Both commands pin A03 here to preserve this campaign's audit. In other
archives, omitting `--baseline` selects the earliest eligible complete full run;
targeted-only or incomplete-only archives still render without a fixed audit.

The overview shows every archived attempt in order, including attempts before
A03, incomplete captures, and targeted runs. Each attempt uses its own planned
entry total. Targeted rates are not full results, and attempts with no usable
entry verdicts are marked N/A. The secondary fixed-baseline audit compares only
matching complete full runs. The collection table uses the latest complete full
run, or only the latest attempt's selected entries if no complete full run exists;
it never unions targeted results into a full result. Case pages show the newest
attempt that selected the entry, separate counts for its own verdict and any
observed children, and links to that attempt's serial evidence. An unobserved
case is not filled in from an older attempt.

`python3 -B -S "$root/export.py"` refreshes `SUMMARY.md`, `ENTRIES.md`,
`overview.json` and `trend.svg` from `site/`. These extra GitHub tables and previews
also support an unavailable audit without inventing a baseline. The report does
not read the previews or `decisions.json`.

## Scope

- Stock [KernelCI package](https://files.kernelci.org/kbuild-gcc-14-riscv-6af40ed05b429d354e3537c3/kselftest.tar.xz), not all upstream targets.
  Each full attempt uses its own installed [registry](runs/A10/kselftest-list.txt),
  not a count of executable files or nested assertions. Both comparable full
  attempts retain 75 entries with `Warning: file … is missing!` as FAIL.
- Local Linux 7.4.0-rc7 build #11, identical Image and effective config across
  the comparison. The build's exact source commit is not established. The
  KernelCI identifier refers to the selftest bundle, not the running kernel.
- Isolated QEMU virt TCG guests, no external NIC, disk or shared host mount.
  `run_kselftest.sh -o 25` with explicit `-t` selectors. The 25-second budget
  is not the default. Some workloads require longer by design. From A03 the
  guest spools stdout/stderr around GNU timeout, closes inherited fd 3 for the
  workload and separates unterminated output from runner verdicts.
- `runs/*/serial.txt.gz` contains the original guest serial streams concatenated
  in plan order. `runner.stderr.txt` records shard boundaries and hashes. Use
  `recipe.json` for requested changes, `config.txt` for effective configuration,
  and `manifest.json` for execution receipts. Test bodies and the upstream
  runner were not edited. Anonymous, duplicate or incomplete subtests may not
  align. An entry PASS does not imply all nested tests passed.

## Reading the attempts

- A01: interrupted under memory pressure. `recover.py` archived the captured
  prefixes without replaying them. Its timestamp and command describe import.
  A02: three shard timeouts and malformed boundaries; the adapter reported
  `boot_failed`, not proof of a kernel boot failure. A03: first complete baseline.
- A04–A08: CPU extensions, cgroup v2, runtime libraries and guest networking.
  A07 still failed after the loader error changed to an ASan startup failure.
- A09: the guest guard interrupted the bonding batch. A10: fresh full rerun
  with smaller driver batches. Changes include SSNPM, cgroup v2, devpts,
  debugfs, loopback, networking modules, userspace tools and shard scheduling.
  Changes in verdicts do not establish individual causes. There is no kernel
  source or config fix here. A04 is outside A10's parent chain even though
  `riscv:pointer_masking` also passes in A10.
- A11: `memory_hugetlb_accounting` on cgroup v2, targeted only. A12: freezer
  timed out after the ptrace subtest passed. A13: isolated GRE still timed out.
  A14: pagemap timed out with Svrsw60t59b. No targeted result replaces A10.

All attempts count toward the cap of 32. After establishing A03, stop after
three consecutive attempts without an entry-level gain. A full attempt must
be comparable and exceed the best full PASS count. For targeted attempts,
first-time PASS transitions against the declared control must outnumber lost
PASS entries. Only matched registered entries count. See [gate](capture/rounds.py).

## Capture provenance

`capture/` contains adapter and preparation sources, not a turnkey image build.
Replaying the report needs none of them. Guest images, package cache, kernel tree
and toolchains are not vendored. Artifact paths in the receipts are relative to
the original execution workspace or identify that workspace. Validate hashes
before reusing external inputs.

| Attempts | Adapter snapshot | Preparation snapshot |
|---|---|---|
| A01 | runner30.py, recover.py | prepare01.py |
| A02 | runner02.py | prepare02.py |
| A03–A08 | runner03.py | prepare03.py |
| A09 | runner.py at `688597a` | prepare09.py |
| A10–A14 | runner.py at `688597a` | prepare.py at `688597a` |

In the capture workspace the active snapshots were named `runner.py` and
`prepare.py`. To recover their exact historical contents, use
`git show 688597aba5384d5a1145b09c4bffa373ad63e144:experiments/rv64-6af40ed0/capture/runner.py`
or the same command with `prepare.py`. The guest used `init` and, from A03,
`timeout`. The A08 overlay was assembled with `guest.py` from Debian riscv64
tools and modules built against the same kernel configuration. See
`env.overlay_files` in each applicable recipe for the input hashes.

## Capture a new bound baseline

Use a new archive. Old recipes identify the source tarball; new recipes
identify the exact `tests.cpio` injected into the ramdisk. These identities
must not be mixed in the fixed-baseline audit, but they would each appear in the
attempt overview. The historical `rounds.py` gate explicitly pins A03 and uses
only the fixed audit for full-run comparisons; it belongs to the old campaign.

The separate workspace needs `Image`, `config.txt`, `opensbi.bin`, `base.gz`,
`kselftest.tar.xz` and `debs/coreutils/usr/bin/timeout`. Packaging also requires
GNU `cpio`. The guest init and timeout wrapper come from `capture/`.
From the repository root:

```sh
capture="$PWD/experiments/rv64-6af40ed0/capture"
workspace=/absolute/path/to/guest-inputs
archive="$workspace/ledger-bound"
(
    cd "$workspace"
    PYTHONPATH="$capture" python3 -B -c \
      'from prepare import prepare; prepare("B01", None, "full", "Baseline", "Pinned inputs", "Establish the fixed test set")'
)
python3 -B -m ksledger --root "$archive" recipe "$workspace/B01.json" \
    --timeout 545 -- python3 -B "$capture/runner.py"
python3 -B -S -m ksledger --root "$archive" report --baseline B01
```

Keep the prepared artifacts immutable. The adapter uses the recipe-relative
kernel and ramdisk in QEMU and checks their digests before dispatch.
The `recipe` command already publishes `site/`; the explicit `report --baseline
B01` above pins the new campaign's audit and requires B01 to be complete and full.
`paths.tests` points to the full installed `/ksft` archive; the source tarball
digest is retained separately in `env.tests_source_sha256`. The adapter rejects
an initramfs whose last archive differs from `paths.tests`, or whose earlier
archives already write into `/ksft`. The guest still checks the running
configuration and the installed registration list.
