import gzip
import json
import os
import re
import shutil
import stat
import subprocess as sp
import sys
import tarfile
import tempfile
from pathlib import Path

# Permit importing this historical preparation helper outside the checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from ksledger.qemu_binding import kernel_config, read_tests, require, sha, verify_digest, verify_initrd

CAPTURE = Path(__file__).resolve().parent
SOURCE_SHA256 = '6f150e270077ecf64596e50d5a4e0a84cb4d8c4e51e6a874c707dccc49410dc8'
BASE_SHA256 = '17dadd6cb22529ee1feda2c1a45c629895491611b52bd09e945ed5b59d3444d3'
INSTALLED_COUNT = 1140
SOURCE_URL = ('https://files.kernelci.org/kbuild-gcc-14-riscv-6af40ed05b429d354e3537c3/'
              'kselftest.tar.xz')


def walk(path):
    yield path
    if stat.S_ISDIR(path.lstat().st_mode):
        for entry in sorted(path.iterdir(), key=os.fsencode):
            yield from walk(entry)


def pack(root, p, dirs):
    names = b''.join(os.fsencode(x.relative_to(root)) + b'\0'
                     for d in dirs for x in walk(root / d))
    with p.open('xb') as w:
        sp.run(['cpio', '--quiet', '--null', '--reproducible', '--owner=0:0', '-o', '-H', 'newc'],
               input=names, cwd=root, stdout=w, check=True)


def build_tests(tests):
    with tempfile.TemporaryDirectory(dir=tests.parent) as tmp, Path('kselftest.tar.xz').open('rb') as src:
        verify_digest(src, SOURCE_SHA256, 'tests_source_sha256')
        root = Path(tmp)
        unpacked = root / 'unpacked'
        unpacked.mkdir()
        explicit_dirs = set()

        def preserve_modes(member, destination):
            # Keep the stock modes, but retain data_filter's path and type checks
            # and do not restore archive owners on the host.
            filtered = tarfile.data_filter(member, destination)
            if member.isdir():
                explicit_dirs.add(Path(filtered.name))
            return filtered.replace(mode=member.mode & 0o7777, mtime=None)

        with tarfile.open(fileobj=src, mode='r:xz', errorlevel=2) as archive:
            archive.extractall(unpacked, filter=preserve_modes)
        # Upstream gen_tar uses a kselftest/ wrapper; KernelCI builds may
        # package the install directory itself.
        suite = unpacked
        wrapped = unpacked / 'kselftest'
        if (wrapped / 'kselftest-list.txt').is_file():
            require(not wrapped.is_symlink() and list(unpacked.iterdir()) == [wrapped],
                    'ambiguous selftest source archive root')
            suite = wrapped
        for entry in walk(suite):
            if stat.S_ISDIR(entry.lstat().st_mode) and entry.relative_to(unpacked) not in explicit_dirs:
                entry.chmod(0o755)
            os.utime(entry, ns=(0, 0), follow_symlinks=False)
        suite.rename(root / 'ksft')
        pack(root, tests, ['ksft'])


def plan_shards(items):
    plans = []
    last_size = None
    for item in items:
        group = item.partition(':')[0]
        if item in ('proc:proc-maps-race', 'ptrace:vmaccess') or group in ('filesystems/file_stressor', 'cpu-hotplug'):
            size = 1
        elif group in ('mm', 'timers', 'net/mptcp', 'cgroup', 'kvm', 'proc', 'ptrace', 'drivers/net'):
            size = 4
        elif group == 'net' or group.startswith(('net/', 'drivers/net/')):
            size = 5
        else:
            size = 36
        if not plans or len(plans[-1]) >= size or group < plans[-1][-1].partition(':')[0] or last_size != size:
            plans.append([])
        plans[-1].append(item)
        last_size = size
    return plans


def prepare(rid, base, scope, title, what, why, cpu='rv64,v=on', setup=':', overlay=None):
    config = Path('config.txt').read_bytes()
    with Path('Image').open('rb') as kernel:
        kernel_config(kernel, config)
    require(b'# CONFIG_LKDTM is not set' in config.splitlines(), 'CONFIG_LKDTM must be disabled')

    trial = Path(rid)
    trial.mkdir()
    tests = trial / 'tests.cpio'
    build_tests(tests)
    with tests.open('rb') as src:
        inventory, _ = read_tests(src)
    ids = inventory.decode('utf-8').splitlines()
    require(len(ids) == len(set(ids)) == INSTALLED_COUNT
            and all(re.fullmatch(r'[a-zA-Z0-9_./:-]+', i) and i.count(':') == 1 for i in ids),
            'unexpected stock kselftest inventory')
    inventory_path = trial / 'kselftest-list.txt'
    inventory_path.write_bytes(inventory)
    items = [x for x in ids if scope in ('full', x, x.partition(':')[0])]
    require(items, f'scope is not in the stock kselftest inventory: {scope}')
    plans = plan_shards(items)

    tree = trial / 'root'
    (tree / 'plans').mkdir(parents=True)
    for n, plan in enumerate(plans):
        (tree / 'plans' / str(n)).write_text('\n'.join(plan) + '\n')
    shutil.copyfile(CAPTURE / 'init', tree / 'audit-init')
    (tree / 'audit-init').chmod(0o755)
    (tree / 'round.sh').write_text(setup + '\n')
    (tree / 'usr/bin').mkdir(parents=True)
    (tree / 'opt').mkdir()
    shutil.copy('debs/coreutils/usr/bin/timeout', tree / 'opt/gnu-timeout')
    shutil.copy(CAPTURE / 'timeout', tree / 'usr/bin')
    if overlay:
        require(not os.path.lexists(Path(overlay) / 'audit-init'), 'overlay replaces /audit-init')
        shutil.copytree(overlay, tree, dirs_exist_ok=True, symlinks=True)
    extra = trial / 'extra.cpio'
    pack(tree, extra, sorted(i.name for i in tree.iterdir()))

    initrd = trial / 'guest.cpio'
    with Path('base.gz').open('rb') as base_file:
        verify_digest(base_file, BASE_SHA256, 'base')
        with gzip.GzipFile(fileobj=base_file, mode='rb') as unpacked, initrd.open('xb') as dest:
            shutil.copyfileobj(unpacked, dest)
            for part in (extra, tests):
                with part.open('rb') as src:
                    shutil.copyfileobj(src, dest)
    with initrd.open('rb') as ramdisk, tests.open('rb') as src:
        verify_initrd(ramdisk, src)

    env = dict(
        kernel=sha('Image'), ramdisk=sha(initrd), tests=sha(tests), tests_source_sha256=SOURCE_SHA256,
        toolchain='KernelCI gcc-14 selftests, local kernel build #11', cpu=cpu,
        qemu=sp.check_output(['qemu-system-riscv64', '--version'], text=True).splitlines()[0],
        firmware=sha('opensbi.bin'), plans=plans, setup=setup,
        adapter=sha(CAPTURE / 'runner.py'), init=sha(tree / 'audit-init'),
        overlay=sha(extra), timeout_sha256=sha(tree / 'usr/bin/timeout'), source=SOURCE_URL,
    )
    obj = dict(
        id=rid, parent_run_id=base, compare_to=base, platform='RV64 QEMU virt TCG 2 vCPU 1536 MiB',
        profile='KernelCI 6af40ed0 / bounded capture / 25 s', scope=scope, version='7.4.0-rc7 #11',
        env=env, ramdisk_method='BusyBox env5 + audit init and per-trial overlay + verified final stock /ksft CPIO',
        paths=dict(kernel='Image', config='config.txt', tests=str(tests), ramdisk=str(initrd),
                   inventory=str(inventory_path)),
        change=dict(kind='environment' if base else 'baseline', title=title, what=what, why=why),
        bind_guest=True,
        notice=('Full runs cover the installed KernelCI registry, not unregistered upstream tests. '
                'The stock runner uses -o 25; raw serial output from isolated QEMU guests is joined in plan order.'),
    )
    with Path(rid + '.json').open('x') as dest:
        dest.write(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
    print(rid, len(items), len(plans), flush=True)


if __name__ == '__main__':
    prepare('A03', None, 'full', 'Full baseline with bounded capture',
            'Keep the original suite and 25 s budget. Spool test output through GNU timeout, close inherited fd 3, separate unterminated lines and isolate long entries.',
            'Previous guests with inherited writer FDs or no final newline lost runner verdicts. Establish complete baseline before adding guest tools.')
