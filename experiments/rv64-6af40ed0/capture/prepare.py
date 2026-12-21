import os,sys,subprocess as sp,hashlib,json,shutil,gzip,re,zlib
from pathlib import Path

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
ids=Path('pkg/kselftest-list.txt').read_text().splitlines()
assert len(ids)==len(set(ids))==1140
assert sha('kselftest.tar.xz')=='6f150e270077ecf64596e50d5a4e0a84cb4d8c4e51e6a874c707dccc49410dc8'
assert sha('base.gz')=='17dadd6cb22529ee1feda2c1a45c629895491611b52bd09e945ed5b59d3444d3'
img=Path('Image').read_bytes();assert zlib.decompress(img[img.index(b'IKCFG_ST\x1f\x8b')+8:],31)==Path('config.txt').read_bytes()
assert b'# CONFIG_LKDTM is not set' in Path('config.txt').read_bytes()
assert all(re.fullmatch(r'[a-zA-Z0-9_./:-]+',i) and i.count(':')==1 for i in ids)

def prepare(rid,base,scope,title,what,why,cpu='rv64,v=on',setup=':',overlay=None):
    trial=Path(rid);trial.mkdir(); tree=trial/'root';tree.mkdir();plans=[]
    items=[x for x in ids if scope in ('full',x,x.partition(':')[0])];assert items
    for i in items:
        group=i.split(':')[0]; size=1 if i in ['proc:proc-maps-race','ptrace:vmaccess'] or group in ['filesystems/file_stressor','cpu-hotplug'] else 4 if group in ['mm','timers','net/mptcp','cgroup','kvm','proc','ptrace','drivers/net'] else 5 if group=='net' or group.startswith(('net/','drivers/net/')) else 36
        if not plans or len(plans[-1])>=size or group<plans[-1][-1].split(':')[0] or last_size!=size: plans.append([])
        plans[-1].append(i);last_size=size
    (tree/'plans').mkdir()
    for n,plan in enumerate(plans):(tree/'plans'/str(n)).write_text('\n'.join(plan)+'\n')
    shutil.copyfile('init',tree/'audit-init');(tree/'audit-init').chmod(0o755)
    (tree/'round.sh').write_text(setup+'\n');(tree/'usr/bin').mkdir(parents=True);(tree/'opt').mkdir();shutil.copy('debs/coreutils/usr/bin/timeout',tree/'opt/gnu-timeout');shutil.copy('timeout',tree/'usr/bin')
    if overlay:shutil.copytree(overlay,tree,dirs_exist_ok=True,symlinks=True)
    if not Path('pkg.cpio').is_file():
        Path('ksft').mkdir();shutil.copytree('pkg','ksft',dirs_exist_ok=True,symlinks=True)
        pack(Path('.'),Path('pkg.cpio'),['ksft'])
    initrd=trial/'guest.cpio';pack(tree,trial/'extra.cpio',[i.name for i in sorted(tree.iterdir())]);
    with initrd.open('xb') as w:
        w.write(gzip.decompress(Path('base.gz').read_bytes()))
        for p in [Path('pkg.cpio'),trial/'extra.cpio']:
            with p.open('rb') as src:shutil.copyfileobj(src,w)
    env=dict(kernel=sha('Image'),ramdisk=sha(initrd),tests=sha('kselftest.tar.xz'),toolchain='KernelCI gcc-14 selftests, local kernel build #11',cpu=cpu,qemu=sp.check_output(['qemu-system-riscv64','--version'],text=True).splitlines()[0],firmware=sha('opensbi.bin'),plans=plans,setup=setup,adapter=sha('runner.py'),init=sha('init'),overlay=sha(trial/'extra.cpio'),timeout_sha256=sha(tree/'usr/bin/timeout'),source='https://files.kernelci.org/kbuild-gcc-14-riscv-6af40ed05b429d354e3537c3/kselftest.tar.xz')
    obj=dict(id=rid,parent_run_id=base,compare_to=base,platform='RV64 QEMU virt TCG 2 vCPU 1536 MiB',profile='KernelCI 6af40ed0 / bounded capture / 25 s',scope=scope,version='7.4.0-rc7 #11',env=env,ramdisk_method='BusyBox env5 + stock KernelCI suite + GNU timeout + audit init + per-trial overlay',paths=dict(kernel='Image',config='config.txt',tests='kselftest.tar.xz',ramdisk=str(initrd),inventory='pkg/kselftest-list.txt'),change=dict(kind='environment' if base else 'baseline',title=title,what=what,why=why),bind_guest=True,notice='KernelCI 安装清单全量，不含上游未注册测试。原版 runner -o 25；多台隔离 QEMU 按计划顺序拼接原始串口。')
    Path(rid+'.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
    print(rid,len(items),len(plans),flush=True)

def pack(root,p,dirs):
    names=[str(x.relative_to(root)) for d in dirs for x in [root/d,*sorted((root/d).rglob('*'))]]
    with p.open('xb') as w:sp.run(['cpio','--quiet','--reproducible','--owner=0:0','-o','-H','newc'],input=('\n'.join(names)+'\n').encode(),cwd=root,stdout=w,check=True)

if __name__=='__main__':prepare('A03',None,'full','Full baseline with bounded capture','Keep the original suite and 25 s budget. Spool test output through GNU timeout, close inherited fd 3, separate unterminated lines and isolate long entries.','Previous guests with inherited writer FDs or no final newline lost runner verdicts. Establish complete baseline before adding guest tools.')
