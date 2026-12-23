"""Boot isolated stock kselftest shards and join byte streams in plan order."""

import concurrent.futures as cf
import hashlib
import json
import os
import shutil
import subprocess as sp
import sys
import time
from functools import partial
from pathlib import Path

# Permit the documented absolute-script invocation from a capture workspace.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ksledger.qemu_binding import kernel_config, read_tests, require, verify_digest, verify_initrd


def preflight(recipe, argv):
    recipe = recipe.resolve()
    spec = json.loads(recipe.read_bytes())
    require(spec.get('bind_guest') is True, 'capture requires bind_guest')
    env = spec['env']
    # Use the same path rule as ksledger.recipe.run. The CLI does not chdir.
    paths = {k: recipe.parent / v for k, v in spec['paths'].items()}
    firmware = recipe.parent / 'opensbi.bin'
    config = paths['config'].read_bytes()
    with (paths['kernel'].open('rb') as kernel, paths['ramdisk'].open('rb') as ramdisk,
          paths['tests'].open('rb') as tests, firmware.open('rb') as bios):
        for name, src in [('kernel', kernel), ('ramdisk', ramdisk), ('tests', tests), ('firmware', bios)]:
            verify_digest(src, env[name], name)
        kernel_config(kernel, config)
        verify_initrd(ramdisk, tests)
        tests.seek(0)
        inventory, hashes = read_tests(tests)
    require(inventory == paths['inventory'].read_bytes(), 'inventory differs from tests CPIO')
    if 'expected_inventory' in paths:
        require(inventory == paths['expected_inventory'].read_bytes(),
                'expected inventory differs from tests CPIO')

    scope = spec['scope']
    expected_args = [] if scope == 'full' else ['-t' if ':' in scope else '-c', scope]
    require(argv == expected_args, 'runner arguments do not match the recipe scope')
    registered = [s.strip() for s in inventory.decode('utf-8').splitlines()
                  if s.strip() and not s.lstrip().startswith('#')]
    selected = [item for item in registered if scope in ('full', item, item.partition(':')[0])]
    plans = env['plans']
    require(selected and isinstance(plans, list) and all(isinstance(p, list) and p for p in plans)
            and [item for plan in plans for item in plan] == selected,
            'shard plans do not match the registered inventory and scope')

    args = [
        'qemu-system-riscv64', '-nodefaults', '-no-user-config', '-M', 'virt',
        '-accel', 'tcg,thread=multi', '-cpu', env['cpu'], '-smp', '2', '-m', '1536M',
        '-display', 'none', '-monitor', 'none', '-nic', 'none', '-serial', 'stdio', '-no-reboot',
        '-bios', str(firmware), '-kernel', str(paths['kernel']), '-initrd', str(paths['ramdisk']),
    ]
    return recipe.parent / spec['id'] / 'logs', plans, args, hashlib.sha256(config).hexdigest(), hashes


def boot(n, *, plans, base_args, out, cfg, hashes):
    start = time.monotonic()
    args = [*base_args, '-append',
            f'console=ttyS0,115200 loglevel=1 panic=1 rdinit=/audit-init batch={n} last={len(plans) - 1}']
    p = out / f'{n:03}.txt'
    with p.open('xb') as fd, p.with_suffix('.err').open('xb') as err:
        try:
            rc = sp.run(args, stdin=sp.DEVNULL, stdout=fd, stderr=err, timeout=215).returncode
        except sp.TimeoutExpired:
            rc = 124
    raw = p.read_bytes()
    ok = (rc == 0 and f'SHARD-END {n} rc='.encode() in raw and f'GUEST-CHECK {n} {cfg}'.encode() in raw
          and all((v + '  ' + k).encode() in raw for k, v in hashes.items()))
    meta = dict(shard=n, seconds=round(time.monotonic() - start, 2), transport=rc, ok=ok,
                sha256=hashlib.sha256(raw).hexdigest(), size=len(raw), argv=args, plan=plans[n])
    p.with_suffix('.json').write_text(json.dumps(meta))
    return p, meta


def main():
    try:
        out, plans, args, cfg, hashes = preflight(Path(os.environ['KSLEDGER_RECIPE']), sys.argv[1:])
    except (OSError, KeyError, ValueError) as exc:
        print(f'capture preflight: {exc}', file=sys.stderr)
        return 1
    out.mkdir()
    ok = True
    cgroup = Path('/proc/self/cgroup').read_text().split('::')[-1].strip()
    cap = Path('/sys/fs/cgroup' + cgroup) / 'memory.max'
    workers = 3 if cap.exists() and cap.read_text().strip() != 'max' else 26
    worker = partial(boot, plans=plans, base_args=args, out=out, cfg=cfg, hashes=hashes)
    with cf.ThreadPoolExecutor(workers) as pool:
        for p, meta in pool.map(worker, range(len(plans))):
            print(json.dumps(meta), file=sys.stderr, flush=True)
            with p.open('rb') as stream:
                shutil.copyfileobj(stream, sys.stdout.buffer)
            sys.stdout.buffer.flush()
            ok &= meta['ok']
    return 0 if ok else 124


if __name__ == '__main__':
    sys.exit(main())
