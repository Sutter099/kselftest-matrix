import sys, json, subprocess as sp, os, collections
from pathlib import Path
from prepare import prepare,sha
root=Path('ledger');site=root/'history';cli=[sys.executable,'-B','-m','ksledger','--root','ledger']
def read(p):return json.loads(Path(p).read_bytes())
def stats():
    o=read(site/'overview.json')['fixed_baseline']; last=0;trials=[];best=o['runs']['A03']['counts']['PASS'];seen=set()
    for i in range(4,len(o['runs'])+1):
        rid=f'A{i:02}'; spec=read(root/'runs'/rid/'manifest.json');ref=spec['compare_to'];d=read(site/'diffs'/ref/rid/'diff.json');p=o['runs'][rid]; fixed=set(o['fixed']);f=[x for x in d['changes'] if x['comparable'] and x['case_id'] in fixed];g=[x['case_id'] for x in f if x['after']['status']=='PASS' and x['before']['status']!='PASS'];loss=[x['case_id'] for x in f if x['before']['status']=='PASS' and x['after']['status']!='PASS'];new=set(g)-seen
        improved=(rid in o['trend'] and p['counts'].get('PASS',0)>best) if spec['scope']=='full' else len(new)>len(loss)
        if rid in o['trend']:best=max(best,p['counts'].get('PASS',0))
        if improved:seen.update(g)
        last=0 if improved else last+1
        trials.append(dict(id=rid,base=ref,scope=spec['requested_scope'],gains=g,lost=loss,improved=improved,streak=last))
        assert last<=3
    return trials

def run(n,base,scope,title,what,why,cpu='rv64,v=on',setup=':',overlay=None,parent=None):
    rid=f'A{n:02}';trials=stats();assert len(trials)+4==n<=32 and (not trials or trials[-1]['streak']<3)
    assert len(list((root/'runs').glob('A*')))==n-1
    prepare(rid,base,scope,title,what,why,cpu,setup,overlay)
    p=Path(rid+'.json');m=read(p);m['parent_run_id']=parent or base
    m['env']['overlay_files']={str(f.relative_to(overlay)):sha(f) for f in sorted(Path(overlay).rglob('*')) if f.is_file()} if overlay else {}
    if ':' in scope:m['change'].update(targets=[scope],explanation={scope:why})
    p.write_text(json.dumps(m,indent=2,ensure_ascii=False)+'\n')
    with (Path(rid)/'receipt.json').open('xb') as out:rc=sp.run([*cli,'recipe',str(p),'--timeout','545','--','python3','-B','runner.py'],stdout=out).returncode
    assert rc in (0,2)
    sp.run([*cli,'report','--baseline','A03'],check=True,stdout=sp.DEVNULL)
    res=read(Path(rid)/'receipt.json');print(res['complete'],res['entries'],res['subs'],res['issues'][:4])
    results=stats();Path('decisions.json').write_text(json.dumps(results,indent=2)+'\n');s=results[-1];print('entry gains',len(s['gains']),s['gains'][:8],'lost',len(s['lost']),s['lost'][:5],'no-gain streak',s['streak'],flush=True)
