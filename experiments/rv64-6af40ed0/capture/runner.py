"""Boot isolated stock kselftest shards and join byte streams in plan order."""
import json, os, sys, time, hashlib, subprocess as sp, concurrent.futures as cf, re
from pathlib import Path

def sha(x):return hashlib.sha256(x).hexdigest()

def boot(n):
    start=time.monotonic()
    args=['qemu-system-riscv64','-nodefaults','-no-user-config','-M','virt','-accel','tcg,thread=multi','-cpu',cpu,'-smp','2','-m','1536M','-display','none','-monitor','none','-nic','none','-serial','stdio','-no-reboot','-bios','opensbi.bin','-kernel','Image','-initrd',str(archive),'-append',f'console=ttyS0,115200 loglevel=1 panic=1 rdinit=/audit-init batch={n} last={len(plans)-1}']
    p=out/f'{n:03}.txt'
    with p.open('xb') as fd,p.with_suffix('.err').open('xb') as err:
        try:rc=sp.run(args,stdin=sp.DEVNULL,stdout=fd,stderr=err,timeout=215).returncode
        except sp.TimeoutExpired:rc=124
    raw=p.read_bytes()
    ok=rc==0 and f'SHARD-END {n} rc='.encode() in raw and f'GUEST-CHECK {n} {cfg}'.encode() in raw and all((v+'  '+k).encode() in raw for k,v in hashes.items())
    meta=dict(shard=n,seconds=round(time.monotonic()-start,2),transport=rc,ok=ok,sha256=sha(raw),size=len(raw),argv=args,plan=plans[n])
    p.with_suffix('.json').write_text(json.dumps(meta))
    return p,meta

if __name__=='__main__':
    spec=json.loads(Path(os.environ['KSLEDGER_RECIPE']).read_text());rid=spec['id'];env=spec['env'];cpu=env['cpu'];out=Path(rid)/'logs';out.mkdir()
    archive=Path(spec['paths']['ramdisk']);plans=env['plans'];cfg=sha(Path('config.txt').read_bytes());hashes={k:sha(Path('pkg',k).read_bytes()) for k in ['kselftest-list.txt','run_kselftest.sh','kselftest/runner.sh']}
    assert [i for plan in plans for i in plan]==[i for i in Path('pkg/kselftest-list.txt').read_text().splitlines() if spec['scope'] in ('full',i,i.partition(':')[0])]
    assert sys.argv[1:]==([] if spec['scope']=='full' else ['-t' if ':' in spec['scope'] else '-c',spec['scope']])
    ok=True
    cap=Path('/sys/fs/cgroup'+Path('/proc/self/cgroup').read_text().split('::')[-1].strip())/'memory.max'
    workers=3 if cap.exists() and cap.read_text().strip()!='max' else 26
    with cf.ThreadPoolExecutor(workers) as pool:
        for p,meta in pool.map(boot,range(len(plans))):
            print(json.dumps(meta),file=sys.stderr,flush=True);sys.stdout.buffer.write(p.read_bytes());sys.stdout.buffer.flush();ok &= meta['ok']
    sys.exit(0 if ok else 124)
