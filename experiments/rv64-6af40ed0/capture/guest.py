from pathlib import Path
import re,subprocess as sp,shutil
base={'libc.so.6','libm.so.6','libgcc_s.so.1','libcap.so.2','libtinfo.so.6','ld-linux-riscv64-lp64d.so.1'}
modules='drivers/net/veth net/llc/llc net/802/stp net/bridge/bridge net/8021q/8021q drivers/net/macvlan drivers/net/ipvlan/ipvlan'.split()
setup='mount -t cgroup2 none /sys/fs/cgroup\nmount -t devpts devpts /dev/pts\nmount -t debugfs debugfs /sys/kernel/debug || echo debugfs-unavailable\nip link set lo up\nip -br addr show dev lo\nfor m in veth llc stp bridge 8021q macvlan ipvlan; do insmod /opt/$m.ko || echo module-unavailable:$m; done\ncat /proc/modules'
def install(tree,src,name):
    dest=tree/name
    if dest.is_file():return
    dest.parent.mkdir(exist_ok=True,parents=True);shutil.copy(src,dest)
    data=sp.check_output(['readelf','-d',str(dest)],text=True)
    for soname in re.findall(r'NEEDED.*?\[([^\]]+)\]',data):
        if soname not in base:
            lib=next(x for x in sorted(Path('debs').glob('*/usr/lib/riscv64-linux-gnu/'+soname)) if x.is_file())
            install(tree,lib,'lib/'+soname)

def build(path):
    t=Path(path); t.mkdir()
    for name in 'ip bridge tc ss ethtool nstat unshare nsenter taskset jq ping readlink tr mktemp realpath getconf'.split():
        src=next(x for x in sorted(Path('debs').glob('*/usr/*bin/'+name)) if x.is_file() and not x.is_symlink())
        install(t,src,'opt/bin/'+name)
    for module in modules:
        sp.run(['riscv64-linux-gnu-strip','--strip-debug','-o',str(t/'opt'/(Path(module).name+'.ko')),'linux/'+module+'.ko'],check=True)
    (t/'etc').mkdir();(t/'etc/hosts').write_text('127.0.0.1 localhost\n::1 localhost\n')
if __name__=='__main__':build('env8')
