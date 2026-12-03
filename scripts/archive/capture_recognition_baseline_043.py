"""Public backup and fresh unchanged-calculator baseline before batch 0.43."""
import hashlib,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
from capture_phase_baseline_036 import scenarios
from rouge.engine.damage import calculate_damage
FILES=('rouge/app.py','rouge/relic_recognition.py','pyproject.toml','AGENTS.md',
    'PROJECT_PROGRESS.md','PROJECT_COMPLETED.md','WORK_IN_PROGRESS.md','README.md')


def main():
    backup=ROOT/'.cache/batch-043-before';backup.mkdir(parents=True,exist_ok=False);hashes={}
    for name in FILES:
        body=(ROOT/name).read_bytes();p=backup/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(body)
        hashes[name]=hashlib.sha256(body).hexdigest()
    (backup/'manifest.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
    folder=ROOT/'.cache/recognition-043';folder.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter();rows=[]
    for i,s in enumerate(scenarios(),1):
        rows.append({'scenario':s,'result':calculate_damage(s)})
        if i%100==0:print(json.dumps({'public_baseline_cases':i}),flush=True)
    assert len(rows)==732
    (folder/'before-public-results.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
    (folder/'baseline.json').write_text(json.dumps({'cases':len(rows),'source_hashes':hashes,
        'seconds':time.perf_counter()-start},indent=2),encoding='utf-8')
    print(json.dumps({'public_cases':len(rows)}),flush=True)


if __name__=='__main__':main()
