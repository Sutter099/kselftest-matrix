# Runner adapter contract

`python3 -m ksledger --root ledger recipe trial/B.json --timeout 3600 -- ./my-guest-adapter`

The recipe interface accepts a trusted foreground build/boot/collection command
or a small bridge to one. The optional built-in RV64 workflow is
`python3 -m ksledger --root ledger qemu --kernel SOURCE --busybox SOURCE --qemu PATH`;
see [source-built experiments](../README.md#build-and-run-from-local-sources).
Use `capture` / `ingest` for already prepared runs. Never run the guest suite
directly on your host. The adapter paths in the following generic example are
illustrative, not shipped binaries.

```json
{
  "id": "B", "parent_run_id": "A", "compare_to": "A",
  "platform": "riscv64 / QEMU virt", "profile": "default", "version": "v1",
  "scope": "riscv:v_initval", "bind_guest": true,
  "ramdisk_method": "Reuse pinned BusyBox initramfs and test overlay",
  "env": {"kernel": "v1-vector", "ramdisk": "rootfs-1", "tests": "ksft-1", "toolchain": "gcc-14"},
  "paths": {
    "kernel": "out/Image", "ramdisk": "initrd.gz", "tests": "test.sha256",
    "config": "out/.config", "inventory": "out/kselftest-list.txt",
    "expected_inventory": "reference/list.txt", "fragment": "vector.config", "build_log": "out/build.log"
  },
  "requires": {"CONFIG_RISCV_ISA_V": "y"},
  "config_reasons": {"CONFIG_RISCV_ISA_V": "Enable kernel vector support"},
  "change": {
    "kind": "config", "title": "Enable V", "what": "Merge vector.config", "why": "Exercise vector checks",
    "targets": ["riscv:v_initval"], "explanation": {"riscv:v_initval": "Check initial register state"}
  }
}
```

- The adapter receives `KSLEDGER_RECIPE` as an absolute path. The caller's working
  directory is unchanged. Resolve paths relative to the recipe, or use absolute
  paths. Use a fresh output directory per attempt. Keep all inputs immutable
  while running. `version` is the requested kernel revision; `ramdisk_method`
  defaults to `prebuilt`. `paths.patch` and `paths.fragment` are optional input
  files copied **before** the adapter runs. The adapter applies the request.
  `requires` with `config_reasons` checks the resulting config, not the fragment.
- `scope` is `full` (no extra arguments), one collection (append `-c NAME`), or
  one program (append `-t COLLECTION:ENTRY`). Forward those arguments unchanged
  to the guest's `./run_kselftest.sh`. Use its default stdout mode, not summary
  mode. A collector like the [guest example](../README.md#guest-contract) emits
  one completion marker after all TAP output. `bind_guest` requires matching
  IKCONFIG SHA-256 and guest inventory in addition to host evidence.
- Supply `paths.expected_inventory` when building from scratch. If present, this
  independent full list takes precedence for planning. Otherwise `paths.inventory`
  must exist before launch. Both use one `collection:entry` per line. Missing or
  different installed lists prevent inclusion in the fixed-baseline audit. The
  attempt still appears as incomplete in the primary overview. The manifest's
  `installed` is the planning list when `inventory_source` is `expected` or
  `mismatch`, not proof of installation. `actual` records seen starts and verdict
  identities, not counts or overrides. Verdicts are always reparsed from raw bytes.
- `paths.kernel`, `ramdisk`, `tests`, `config`, `inventory` name files, not
  directories. Use the bundle itself or a checksum file covering the complete
  installed suite, runner and helpers. `env.kernel/ramdisk/tests/toolchain` are
  required identifiers. `observed` records local SHA-256 after exit. A 64-hex
  asset identifier is checked against the file. An asset path or hash alone
  does not prove which bytes a guest loaded. Store large assets externally.
- `parent_run_id` describes derivation; `compare_to` alone maps to legacy `base`.
  Both default to null. References must already exist. Omit `change` if unknown;
  otherwise include `kind/title/what/why`. Use `retest` and `reverted` as kinds,
  not execution statuses. Each supplied target needs an explanation. `config`
  requires `requires`. The report does not infer causation from these notes.
- Raw serial is stdout, unless `paths.serial` names a **new** uncompressed output
  file. In file mode stdout is separate and cannot substitute for missing serial.
  Stderr and optional `paths.build_log` never feed the parser. Return 0 for
  successful transport even with TAP failures, 10 for build failure, 11 for
  boot failure, 124 for timeout. Other nonzero exits are runner failures. The
  local timeout stops the adapter process group; remote cleanup belongs to it.
- Each valid attempt creates `runs/ID/` with manifest, `recipe.json`, `config.txt`,
  `serial.txt.gz`, `changes.txt`, `runner.stderr.txt`, `seal.json` and available
  attachments listed in `extras`. Missing config uses an empty placeholder and
  `config_available=false`; no diff is inferred from empty data. Exit 2 means
  sealed but incomplete, 1 means an error. Invalid inputs and duplicate IDs fail
  before launch. Host loss, process termination or storage failure during capture
  can prevent sealing. Keep runner-side backups; never retry under an existing ID.

## Common RV64 adapter

`ksledger.qemu_build` prepares the kernel, test installation and ramdisk from local
sources. `ksledger.qemu_adapter` boots those prepared inputs; it does not invoke
the old external shell scripts. `ksledger.qemu_binding` provides shared CPIO,
digest and embedded-kernel-config checks, also used by the historical RV64 runner.

To inspect inputs before booting, add `--prepare-only` to `ksledger qemu`. Then
record the prepared recipe from the checkout (or with the package on PYTHONPATH):

```sh
python3 -B -m ksledger --root ledger/rv64 recipe ledger/rv64/inputs/R01/recipe.json \
  --timeout 3610 -- python3 -B -m ksledger.qemu_adapter
```

The outer collector timeout should exceed the recipe's guest timeout; the
`qemu` command adds ten seconds automatically. QEMU remains in the collector's
process group, so an outer timeout also terminates it. The adapter's own timeout
kills and reaps QEMU and returns 124. A missing/invalid guest completion marker
is a boot failure, never a successful test capture.

For a BusyBox guest, preparation cross-compiles the small native
`guest_timeout.c` supervisor using the configured cross compiler and static C
runtime. It replaces only BusyBox timeout, not an existing GNU timeout. Normal
deadline expiry returns 124; application exit codes and signal deaths before
the deadline are preserved. Forced SIGKILL retains status 137. No 143-to-124
guessing is applied. The helper is included in the hashed ramdisk.

Prepared recipes use `paths.tests` for the full `tests.cpio`, not merely a list
of registered names. The ramdisk must end in that exact archive, with no earlier
layer writing `/ksft`. The guest checks the pinned full-file checksum manifest,
running IKCONFIG and registered inventory before executing tests. Standard runner
arguments are quoted for POSIX sh; arbitrary guest shell commands are not accepted.
Test failures remain TAP verdicts: successful transport returns zero even when a
test fails. `# KSELFTEST-DONE` is emitted only after the official runner finishes.

`env.qemu` and `env.firmware` hold paths, with `qemu_sha256` and `firmware_sha256`
pinning their bytes. Other prepared fields include `config_sha256`,
`tests_manifest_sha256`, CPU/memory/SMP settings, both timeouts and an authenticated
completion token. The adapter resolves paths relative to `KSLEDGER_RECIPE`, not
the caller's working directory. Changing a prepared asset requires preparing a
new experiment; old sealed records are never rewritten.

## Reporting and publication

Use Python 3.12+ on Linux. After sealing a complete or incomplete attempt,
`recipe` automatically publishes the same `site/` report as `capture`, `ingest`
and `annotate`. To regenerate it offline without invoking the adapter:

```sh
python3 -B -m ksledger --root ledger report
python3 -B -m ksledger --root ledger verify
```

Open `ledger/site/index.html`. There is one HTML generator and one `verify`
interface; Markdown, CSV and evidence exports remain in the same snapshot.
`--baseline ID` optionally pins a complete full run for the secondary audit;
otherwise the earliest eligible complete full run is used. Pass the same override
to `report` and `verify`. A targeted-only or incomplete-only archive still renders
without an audit. Its collection summary covers only the latest attempt's
selected entries, not a union of attempts or a complete full-suite result.
Use `verify --site PATH --head RECEIPT` for a published copy and separately pinned
archive head. Dereference `site/` when copying it; do not publish only the symlink.
