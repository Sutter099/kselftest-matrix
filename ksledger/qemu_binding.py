"""Validate inputs for the uncompressed, concatenated newc capture format."""

import hashlib
import mmap
import os
import re
import stat
import zlib

BLOCK = 128 * 1024
GUEST_FILES = ('kselftest-list.txt', 'run_kselftest.sh', 'kselftest/runner.sh')


class BindingError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise BindingError(message)


def sha(path):
    with open(path, 'rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


def verify_digest(src, expected, name):
    require(isinstance(expected, str) and re.fullmatch('[0-9a-fA-F]{64}', expected),
            f'env.{name} must be a SHA-256 digest')
    require(hashlib.file_digest(src, 'sha256').hexdigest() == expected.lower(),
            f'{name} SHA-256 mismatch: {src.name}')
    src.seek(0)


def kernel_config(kernel, config):
    # An independently populated builtin initramfs could already contain /ksft.
    require(b'CONFIG_INITRAMFS_SOURCE=""' in config.splitlines(),
            'config must specify an empty built-in initramfs')
    with mmap.mmap(kernel.fileno(), 0, access=mmap.ACCESS_READ) as image:
        marker = image.find(b'IKCFG_ST\x1f\x8b')
        require(marker != -1, 'kernel IKCONFIG is missing')
        start = marker + len(b'IKCFG_ST')
        end = image.find(b'IKCFG_ED', start)
        require(end != -1, 'kernel IKCONFIG is incomplete')
        try:
            embedded = zlib.decompress(image[start:end], wbits=31)
        except zlib.error as exc:
            raise BindingError('kernel IKCONFIG is malformed') from exc
    require(config == embedded, 'config differs from kernel IKCONFIG')


def newc_members(src, end):
    """Yield (name, kind, nlink, size), positioned at the member's data.

    Accept only the uncompressed newc subset emitted by pack and used by the
    decompressed base. A trailer is required before zero padding or EOF.
    """
    in_archive = False
    while src.tell() < end:
        pos = src.tell()
        lead = src.read(1)
        if lead == b'\0' and not in_archive:
            continue
        header = lead + src.read(109)
        require(pos % 4 == 0 and pos + 110 <= end and header[:6] == b'070701'
                and re.fullmatch(rb'[0-9a-fA-F]{104}', header[6:]),
                f'unsupported or malformed newc header at offset {pos}')
        mode, nlink, size, namesize, checksum = (
            int(header[i:i + 8], 16) for i in (14, 38, 54, 94, 102)
        )
        body = (pos + 110 + namesize + 3) & ~3
        next_header = (body + size + 3) & ~3
        require(1 < namesize <= 4096 and next_header <= end and not checksum,
                f'malformed newc member at offset {pos}')
        raw_name = src.read(namesize)
        require(raw_name.endswith(b'\0') and b'\0' not in raw_name[:-1],
                f'malformed newc name at offset {pos}')
        name = raw_name[:-1]
        src.seek(body)
        in_archive = name != b'TRAILER!!!'
        kind = stat.S_IFMT(mode)
        if in_archive:
            require(mode <= 0xffff and kind in CPIO_TYPES and nlink > 0,
                    f'invalid newc mode or links for {name!r}')
            if kind == stat.S_IFLNK:
                require(0 < size < 4096 and b'\0' not in src.read(size),
                        f'invalid newc symbolic link for {name!r}')
                src.seek(body)
            else:
                require(kind == stat.S_IFREG or size == 0,
                        f'unexpected newc payload for {name!r}')
        else:
            require(mode == size == 0, 'malformed newc trailer')
        yield name, kind, nlink, size
        src.seek(next_header)
    require(not in_archive, 'missing newc trailer')


CPIO_TYPES = {
    stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK, stat.S_IFCHR,
    stat.S_IFBLK, stat.S_IFIFO, stat.S_IFSOCK,
}
SUITE_TYPES = {stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK}


def scan_cpio(src, end, *, suite):
    dirs = {b''}
    suite_members = {}  # selected logical file names -> (byte offset, size)
    seen = set()
    archives = 0
    needed = {b'ksft/' + name.encode(): name for name in GUEST_FILES} if suite else {}
    for name, kind, nlink, size in newc_members(src, end):
        if name == b'TRAILER!!!':
            archives += 1
            continue
        require(not suite or not archives, 'tests CPIO must be one archive')
        if name.removeprefix(b'./') == b'.' or name == b'./':
            require(not suite and kind == stat.S_IFDIR, f'invalid CPIO root {name!r}')
            continue
        name = name.removeprefix(b'./')
        parts = name.split(b'/')
        require(all(part not in (b'', b'.', b'..') and len(part) <= 255 for part in parts),
                f'noncanonical CPIO path: {name!r}')
        under_ksft = parts[0] == b'ksft'
        if suite:
            require(under_ksft and kind in SUITE_TYPES,
                    f'tests CPIO entry is not a /ksft file, directory or symlink: {name!r}')
            require(name not in seen, f'duplicate tests CPIO path: {name!r}')
            seen.add(name)
        else:
            require(not under_ksft, f'initrd prefix writes /ksft: {name!r}')
        # Every ancestor must have been established as a directory, not an
        # alias through which VFS path lookup could redirect the write to /ksft.
        require(name.rpartition(b'/')[0] in dirs, f'CPIO parent is not a directory: {name!r}')
        if kind == stat.S_IFDIR:
            dirs.add(name)
        else:
            require(name not in dirs, f'CPIO replaces a directory: {name!r}')
        if name in needed:
            require(kind == stat.S_IFREG and nlink == 1,
                    f'tests CPIO binding is not a standalone regular file: {name!r}')
            suite_members[needed[name]] = (src.tell(), size)
    require(archives > 0, 'missing newc archive')
    if suite:
        require(archives == 1, 'tests CPIO must be one archive')
        require(b'ksft' in dirs and suite_members.keys() == set(GUEST_FILES),
                'tests CPIO is missing /ksft or a guest binding file')
    return suite_members


def read_tests(tests):
    tests.seek(0)
    members = scan_cpio(tests, os.fstat(tests.fileno()).st_size, suite=True)
    inventory_name = GUEST_FILES[0]
    pos, size = members[inventory_name]
    tests.seek(pos)
    inventory = tests.read(size)
    hashes = {inventory_name: hashlib.sha256(inventory).hexdigest()}
    for name in GUEST_FILES[1:]:
        pos, remaining = members[name]
        tests.seek(pos)
        h = hashlib.sha256()
        while remaining:
            block = tests.read(min(BLOCK, remaining))
            require(block, f'truncated tests CPIO binding: {name}')
            h.update(block)
            remaining -= len(block)
        hashes[name] = h.hexdigest()
    return inventory, hashes


def verify_initrd(ramdisk, tests):
    prefix_end = os.fstat(ramdisk.fileno()).st_size - os.fstat(tests.fileno()).st_size
    mismatch = 'ramdisk does not end with the exact tests CPIO'
    require(prefix_end > 0 and prefix_end % 4 == 0, mismatch)
    ramdisk.seek(prefix_end)
    tests.seek(0)
    while (block := tests.read(BLOCK)):
        require(ramdisk.read(len(block)) == block, mismatch)
    ramdisk.seek(0)
    scan_cpio(ramdisk, prefix_end, suite=False)
