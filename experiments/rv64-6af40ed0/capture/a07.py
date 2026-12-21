from rounds import run
import shutil
from pathlib import Path
p=Path('env7/lib');p.mkdir(parents=True)
for pkg,name in [('libubsan1','libubsan.so.1'),('libstdc++6','libstdc++.so.6')]:
    shutil.copy(Path('debs',pkg,'usr/lib/riscv64-linux-gnu',name),p/name)
run(7,'A03','filesystems/openat2','Supply missing UBSan runtime','Add Debian riscv64 libubsan and libstdc++ to the initramfs.','All four entries fail in the dynamic loader before the test body.',overlay='env7')
