import gzip
import hashlib
import importlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

CAPTURE = Path(__file__).resolve().parents[1] / 'experiments/rv64-6af40ed0/capture'
CONFIG = b'CONFIG_INITRAMFS_SOURCE=""\n# CONFIG_LKDTM is not set\n'
IMAGE = b'kernel IKCFG_ST' + gzip.compress(CONFIG, mtime=0) + b'IKCFG_ED'
INVENTORY = b'mm:a\nmm:b\n'
FILES = {
    'kselftest-list.txt': INVENTORY,
    'run_kselftest.sh': b'fixture adapter\n',
    'kselftest/runner.sh': b'fixture runner\n',
    'mm/unregistered': b'an unregistered installed test body\n',
}
DIR = stat.S_IFDIR | 0o755
FILE = stat.S_IFREG | 0o755
LINK = stat.S_IFLNK | 0o777


def digest(data):
    return hashlib.sha256(data).hexdigest()


def newc(*entries):
    result = bytearray()
    for ino, (name, mode, data) in enumerate([*entries, ('TRAILER!!!', 0, b'')], 1):
        name = name.encode() + b'\0'
        fields = (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name), 0)
        result += b'070701' + ''.join(f'{n:08x}' for n in fields).encode() + name
        result += b'\0' * (-len(result) % 4)
        result += data
        result += b'\0' * (-len(result) % 4)
    return bytes(result) + b'\0' * (-len(result) % 512)


BASE = newc(('.', DIR, b''), ('bin', DIR, b''), ('bin/sh', LINK, b'busybox'))
TESTS = newc(
    ('ksft', DIR, b''), ('ksft/kselftest', DIR, b''), ('ksft/mm', DIR, b''),
    *(('ksft/' + name, FILE, data) for name, data in FILES.items()),
)


class QemuCaptureTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name, 'workspace')
        self.other = Path(temp.name, 'unrelated cwd')
        self.workspace.mkdir()
        self.other.mkdir()
        self.bindir = Path(temp.name, 'bin')
        self.bindir.mkdir()
        self.qemu_call = Path(temp.name, 'qemu-argv.json')
        fake = self.bindir / 'qemu-system-riscv64'
        fake.write_text(
            f'#!{sys.executable}\n'
            'import json, sys\nfrom pathlib import Path\n'
            'if sys.argv[1:] == ["--version"]:\n'
            '    print("qemu offline fixture")\n    sys.exit(0)\n'
            f'Path({str(self.qemu_call)!r}).write_text(json.dumps(sys.argv[1:]))\n'
            'print("SHARD-END 0 rc=0")\n'
            f'print("GUEST-CHECK 0 {digest(CONFIG)}  -")\n'
            + ''.join(f'print({f"{digest(FILES[name])}  {name}"!r})\n' for name in (
                'kselftest-list.txt', 'run_kselftest.sh', 'kselftest/runner.sh',
            ))
        )
        fake.chmod(0o755)
        (self.workspace / 'trial').mkdir()
        (self.workspace / 'assets').mkdir()
        self.recipe = self.workspace / 'trial.json'
        self.spec = {
            'id': 'trial', 'scope': 'mm:b', 'bind_guest': True,
            'paths': dict(kernel='assets/Image.verified', config='assets/config.verified',
                          inventory='trial/inventory.txt', tests='trial/tests.cpio',
                          ramdisk='trial/boot.cpio'),
            'env': dict(cpu='rv64', plans=[['mm:b']]),
        }
        self.put('kernel', IMAGE)
        self.put('ramdisk', BASE + TESTS)
        self.put('tests', TESTS)
        self.put('config', CONFIG)
        self.put('inventory', INVENTORY)
        (self.workspace / 'opensbi.bin').write_bytes(b'firmware')
        self.spec['env']['firmware'] = digest(b'firmware')
        self.env = dict(os.environ, KSLEDGER_RECIPE=str(self.recipe),
                        PATH=str(self.bindir) + os.pathsep + os.environ.get('PATH', ''))
        for name in ('Image', 'opensbi.bin', 'config.txt'):
            (self.other / name).write_bytes(b'unrelated input')

    def put(self, asset, data, rehash=True):
        (self.workspace / self.spec['paths'][asset]).write_bytes(data)
        if rehash and asset in ('kernel', 'ramdisk', 'tests'):
            self.spec['env'][asset] = digest(data)

    def launch(self):
        self.recipe.write_text(json.dumps(self.spec))
        return subprocess.run(
            [sys.executable, '-B', str(CAPTURE / 'runner.py'), '-t', 'mm:b'],
            cwd=self.other, env=self.env, capture_output=True, text=True, timeout=5,
        )

    def assert_rejected(self, diagnostic):
        result = self.launch()
        self.assertNotEqual(result.returncode, 0, result)
        self.assertIn(diagnostic, result.stderr)
        self.assertFalse(self.qemu_call.exists(), result)

    def test_qemu_uses_recipe_assets_from_another_working_directory(self):
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads(self.qemu_call.read_text())
        for opt, key in [('-kernel', 'kernel'), ('-initrd', 'ramdisk')]:
            self.assertEqual(Path(args[args.index(opt) + 1]), self.workspace / self.spec['paths'][key])
        self.assertEqual(Path(args[args.index('-bios') + 1]), self.workspace / 'opensbi.bin')

    def test_changed_kernel_is_rejected_before_qemu(self):
        self.put('kernel', b'not the nominated Image', rehash=False)
        self.assert_rejected('kernel SHA-256 mismatch')

    def test_changed_ramdisk_is_rejected_before_qemu(self):
        self.put('ramdisk', BASE + TESTS + b'\0', rehash=False)
        self.assert_rejected('ramdisk SHA-256 mismatch')

    def test_changed_standalone_suite_is_rejected_before_qemu(self):
        self.put('tests', TESTS + b'\0', rehash=False)
        self.assert_rejected('tests SHA-256 mismatch')

    def test_changed_firmware_is_rejected_before_qemu(self):
        (self.workspace / 'opensbi.bin').write_bytes(b'replaced firmware')
        self.assert_rejected('firmware SHA-256 mismatch')

    def test_wrong_suite_contents_even_with_correct_ramdisk_hash(self):
        redone = (BASE + TESTS).replace(b'an unregistered', b'an altered     ')
        self.put('ramdisk', redone)
        self.assert_rejected('does not end with the exact tests CPIO')

    def test_suite_in_an_earlier_segment_is_not_proof(self):
        overlay = newc(('ksft', DIR, b''), ('ksft/extra', FILE, b'bogus'))
        self.put('ramdisk', BASE + TESTS + overlay)
        self.assert_rejected('does not end with the exact tests CPIO')

    def test_earlier_layer_cannot_contribute_any_ksft_path(self):
        for overlay in (TESTS, newc(('./ksft', DIR, b''), ('./ksft/extra', FILE, b'other'))):
            with self.subTest(overlay_size=len(overlay)):
                self.put('ramdisk', BASE + overlay + TESTS)
                self.assert_rejected('prefix writes /ksft')

    def test_prefix_cannot_traverse_symlinks_or_parent_components(self):
        alias = newc(('alias', LINK, b'/ksft'), ('alias/extra', FILE, b'other'))
        traversal = newc(('dir', DIR, b''), ('dir/../ksft', DIR, b''))
        for overlay, diagnostic in [(alias, 'CPIO parent is not a directory'),
                                    (traversal, 'noncanonical CPIO path')]:
            with self.subTest(diagnostic=diagnostic):
                self.put('ramdisk', BASE + overlay + TESTS)
                self.assert_rejected(diagnostic)

    def test_unrecognized_prefix_is_rejected_even_with_matching_hash(self):
        compressed = gzip.compress(TESTS, mtime=0)
        padding = b'\0' * (-len(compressed) % 4)
        self.put('ramdisk', BASE + compressed + padding + TESTS)
        self.assert_rejected('unsupported or malformed newc header')

    def test_internal_inventory_must_match_ledger_inventory(self):
        self.put('inventory', b'mm:b\n')
        self.assert_rejected('inventory differs from tests CPIO')

    def test_config_must_match_the_launched_kernel(self):
        self.put('config', CONFIG + b'CONFIG_OTHER=y\n')
        self.assert_rejected('config differs from kernel IKCONFIG')

    def test_tests_cpio_cannot_install_unbound_files_outside_ksft(self):
        tests = newc(('ksft', DIR, b''), ('extra', FILE, b'outside /ksft'))
        self.put('tests', tests)
        self.put('ramdisk', BASE + tests)
        self.assert_rejected('tests CPIO entry is not a /ksft')

    def test_extra_archives_are_not_valid_tests_artifacts(self):
        tests = TESTS + newc(('ksft', DIR, b''), ('ksft/extra', FILE, b'other'))
        self.put('tests', tests)
        self.put('ramdisk', BASE + tests)
        self.assert_rejected('tests CPIO must be one archive')

    @unittest.skipUnless(shutil.which('cpio'), 'capture preparation requires GNU cpio')
    def test_prepare_ignores_old_cache_and_binds_reproducible_complete_suite(self):
        ws = self.workspace
        (ws / 'Image').write_bytes(IMAGE)
        (ws / 'config.txt').write_bytes(CONFIG)
        (ws / 'base.gz').write_bytes(gzip.compress(BASE, mtime=0))
        (ws / 'pkg').mkdir()
        (ws / 'pkg/kselftest-list.txt').write_bytes(b'cache:must_not_be_used\n')
        (ws / 'pkg.cpio').write_bytes(b'stale cache')
        timeout = ws / 'debs/coreutils/usr/bin/timeout'
        timeout.parent.mkdir(parents=True)
        timeout.write_bytes(b'fixture helper\n')
        tar = ws / 'kselftest.tar.xz'
        with tarfile.open(tar, 'w:xz') as out:
            for name, data in FILES.items():
                info = tarfile.TarInfo('kselftest/' + name)
                info.size = len(data)
                info.mode = 0o751 if name == 'mm/unregistered' else 0o755
                out.addfile(info, io.BytesIO(data))
            info = tarfile.TarInfo('kselftest/mm/link')
            info.type = tarfile.SYMTYPE
            info.linkname = 'unregistered'
            out.addfile(info)
        with patch.object(sys, 'path', [str(CAPTURE), *sys.path]):
            prepare = importlib.import_module('prepare')
        with (chdir(ws), patch.dict(os.environ, self.env),
              patch.object(prepare, 'SOURCE_SHA256', digest(tar.read_bytes())),
              patch.object(prepare, 'BASE_SHA256', digest((ws / 'base.gz').read_bytes())),
              patch.object(prepare, 'INSTALLED_COUNT', 2)):
            for rid in ('new-a', 'new-b'):
                prepare.prepare(rid, None, 'full', 'title', 'what', 'why')
        spec = json.loads((ws / 'new-a.json').read_text())
        tests = (ws / spec['paths']['tests']).read_bytes()
        self.assertEqual(spec['env']['tests'], digest(tests))
        self.assertEqual(spec['env']['tests_source_sha256'], digest(tar.read_bytes()))
        self.assertEqual((ws / spec['paths']['inventory']).read_bytes(), INVENTORY)
        self.assertTrue((ws / spec['paths']['ramdisk']).read_bytes().endswith(tests))
        unpacked = ws / 'suite-check'
        unpacked.mkdir()
        subprocess.run(
            ['cpio', '--quiet', '-id'], cwd=unpacked, input=tests, check=True, timeout=5,
        )
        unregistered = unpacked / 'ksft/mm/unregistered'
        self.assertEqual(unregistered.read_bytes(), FILES['mm/unregistered'])
        self.assertEqual(stat.S_IMODE(unregistered.stat().st_mode), 0o751)
        self.assertEqual((unpacked / 'ksft/mm/link').readlink(), Path('unregistered'))
        other = json.loads((ws / 'new-b.json').read_text())
        self.assertEqual((ws / other['paths']['tests']).read_bytes(), tests)
