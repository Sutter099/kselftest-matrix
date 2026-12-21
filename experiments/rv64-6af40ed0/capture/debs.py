from pathlib import Path
import re,json,lzma,hashlib,subprocess as sp,sys,concurrent.futures
p=Path('packages.json')
if not p.exists():
 data={}
 with lzma.open('Packages.xz','rt') as f:
  for l in f:
   k,_,v=l.partition(': ')
   if k=='Package': entry=data[v.strip()]={}
   if k in ('SHA256','Filename','Depends'):entry[k]=v.strip()
 p.write_text(json.dumps(data))
data=json.loads(p.read_text())
def get(k):
 if k not in data: print('unknown',k);return
 info=data[k]; path=Path('debs')/(k+'.deb'); folder=path.with_suffix('');path.parent.mkdir(exist_ok=True)
 if not path.exists():sp.run(['curl','--max-time','75','--retry','2','-fsSL','https://deb.debian.org/debian/'+info['Filename'],'-o',str(path)],check=True)
 assert hashlib.sha256(path.read_bytes()).hexdigest()==info['SHA256']
 if not folder.exists(): sp.run(['dpkg-deb','-x',str(path),str(folder)],check=True)
 print(k,info.get('Depends','')[:200])
with concurrent.futures.ThreadPoolExecutor(6) as pool: list(pool.map(get,sys.argv[1:]))
