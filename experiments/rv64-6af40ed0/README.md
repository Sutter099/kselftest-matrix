# RV64 QEMU · KernelCI 6af40ed0

[Current collections](SUMMARY.md) · [Entry pairs and line ranges](ENTRIES.md) · [Stop decisions](decisions.json) · [Overview data](overview.json)

## Replay offline

From the repository root, with Python 3.11+ on Linux:

```sh
root=experiments/rv64-6af40ed0
python3 -B -S -m ksledger --root "$root" report --baseline A03
python3 -B -S -m ksledger --root "$root" verify --baseline A03 --head b3a98c03aa956f7669d7de16a3b0efeb13a54bf488eaf1934f1c11d1931770f8
```

Open `history/index.html` under this directory. The HTML includes the interactive
trend, change index, individual case histories and both sides of comparisons.
`python3 -B -S "$root/export.py"` refreshes the GitHub tables and static previews
from that report. The report does not read the previews or `decisions.json`.

## Scope

- Stock [KernelCI package](https://files.kernelci.org/kbuild-gcc-14-riscv-6af40ed05b429d354e3537c3/kselftest.tar.xz), not all upstream targets.
  The [registry](runs/A10/kselftest-list.txt) is the denominator, not a count of
  executable files or nested assertions. Both full comparisons retain 75 entries
  with `Warning: file … is missing!` as FAIL.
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

`capture/` contains historical adapter and preparation sources, not a turnkey
image build. Replaying the report needs none of them. Guest images, package
cache, kernel tree and toolchains are not vendored. Artifact paths in the
receipts are relative to the original execution workspace or identify that
workspace. Validate hashes before reusing external inputs.

| Attempts | Adapter snapshot | Preparation snapshot |
|---|---|---|
| A01 | runner30.py, recover.py | prepare01.py |
| A02 | runner02.py | prepare02.py |
| A03–A08 | runner03.py | prepare03.py |
| A09 | runner.py | prepare09.py |
| A10–A14 | runner.py | prepare.py |

In the capture workspace the active snapshots were named `runner.py` and
`prepare.py`. The guest used `init` and, from A03, `timeout`. The A08 overlay
was assembled with `guest.py` from Debian riscv64 tools and modules built
against the same kernel configuration. See `env.overlay_files` in each
applicable recipe for the input hashes.
