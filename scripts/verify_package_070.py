"""Build public wheel offline and instantiate both visual asset readers in isolation."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,time,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def source_hashes():
    files=[ROOT/'pyproject.toml',ROOT/'rouge/data/recipient-lifecycle.json',ROOT/'rouge/data/relic-mechanics.json',ROOT/'rouge/data/summon-module-rules.json',Path(__file__),*(ROOT/'rouge').rglob('*.py'),
           *[p for group in ('visual-anchors','page-features')
             for p in (ROOT/'rouge/data'/group).iterdir() if p.is_file()]]
    return {p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(set(files))}


def main():
    started=time.perf_counter();before=source_hashes()
    folder=ROOT/'.cache/package-070'/str(time.time_ns())
    folder.mkdir(parents=True)
    # Build from a fresh public-only staging directory. Package discovery must
    # not walk this workspace's large research/venv trees or use old build/lib.
    with tempfile.TemporaryDirectory(prefix='public-build-',dir=folder) as staged:
        source=Path(staged).resolve();assert source.is_relative_to(folder.resolve())
        shutil.copy2(ROOT/'pyproject.toml',source/'pyproject.toml')
        shutil.copytree(ROOT/'rouge',source/'rouge',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        with (folder/'build.log').open('x',encoding='utf-8') as stream:
            subprocess.run([sys.executable,'-m','pip','wheel','--no-deps','--no-build-isolation',
                '--no-index','--wheel-dir',str(folder),str(source)],cwd=source,stdout=stream,
                stderr=subprocess.STDOUT,check=True,timeout=180)
    wheels=list(folder.glob('*.whl'));assert len(wheels)==1
    wheel=wheels[0]
    assert '-0.70.0-' in wheel.name,wheel.name
    with zipfile.ZipFile(wheel) as archive:
        names=archive.namelist()
        assert not any('.local/' in n or 'local-settings' in n or 'samples/' in n or '.cache/' in n for n in names)
        expected=[p.relative_to(ROOT).as_posix() for group in ('visual-anchors','page-features')
                  for p in (ROOT/'rouge/data'/group).iterdir() if p.is_file()]
        python_files=[p.relative_to(ROOT).as_posix() for p in (ROOT/'rouge').rglob('*.py')]
        checked=expected+python_files+['rouge/data/recipient-lifecycle.json','rouge/data/relic-mechanics.json','rouge/data/summon-module-rules.json','rouge/data/original-animation-references.json']
        assert all(n in names for n in checked),sorted(set(checked)-set(names))
        for name in checked:
            assert archive.read(name)==(ROOT/name).read_bytes(),name
        with tempfile.TemporaryDirectory() as tmp:
            archive.extractall(tmp)
            env=dict(os.environ,PYTHONPATH=tmp,PYTHONIOENCODING='utf-8')
            code="""import json
from pathlib import Path
from importlib.metadata import version
import numpy as np
import rouge
from rouge.vision.page_features import PageFeatureRouter
from rouge.vision.visual_recognition import VisualReader
from rouge.vision.page_ocr import PageOCR
from rouge.storage.recipient_state import lifecycle_rules
from rouge.engine.relics import mechanics
assert mechanics()['relics']['rogue_6_relic_legacy_74']['effects'][0]['profession']=='medic'
from rouge.engine.attribute_limits import effective_attack_speed, attack_speed_attribute
assert effective_attack_speed(0)==20 and attack_speed_attribute(1000)==1000
assert len(lifecycle_rules())==7
from rouge.engine.damage import calculate_damage
r=calculate_damage({'operator':'char_110_deepcl','skill':1,'elite':2,'level':70,
    'module_id':'uniequip_002_deepcl','module_level':3,'relic_ids':['rogue_6_relic_legacy_134','rogue_6_relic_legacy_91']})
t=r['relic_token_stats'][0]
assert abs(t['hp']-3014.15)<1e-7 and abs(t['regeneration_rate']-30.1415)<1e-7
seven=calculate_damage({'operator':'char_110_deepcl','skill':1,'elite':2,'level':70,
    'module_id':'uniequip_002_deepcl','module_level':3,'summon_count':7,
    'relic_ids':['rogue_6_relic_legacy_134','rogue_6_relic_legacy_91']})
token=lambda x:next(c for c in x['components'] if c['name']=='触手')
assert token(seven)['total']==token(r)['total']*7
assert seven['relic_token_stats'][0]['module_reference']['concurrent_limit']==7
try:calculate_damage({'operator':'char_110_deepcl','skill':1,'summon_count':5})
except ValueError:pass
else:raise AssertionError('Unequipped default cap must stay four.')
assert Path(rouge.__file__).resolve().is_relative_to(Path.cwd())
assert version('rouge-blackflow-helper')=='0.70.0'
from rouge.engine.multi_melee import relative_wait
assert relative_wait(.6)[2]==4
wine=calculate_damage({'operator':'char_1042_phatm2','skill':1,'base_attack':1000,'window_seconds':.51})
assert wine['total_damage']==1500 and wine['estimate']['skill']['total_damage']==9000
assert wine['estimate']['skill']['cycle_seconds'] is None
assert wine['timing']['streams'][0]['release_frames']==[15,27]
a=PageFeatureRouter(); b=VisualReader(cache_enabled=False)
assert a._plan_cache is None and b.cache_enabled is False
calls=[]
def provider(image):
    calls.append(image.shape)
    return [[[[0.,0.],[4.,0.],[4.,4.],[0.,4.]],'provider',.9]],None
c=PageOCR(provider,cache_enabled=False)
raw,_=c.read(np.zeros((20,30,3),np.uint8),regions=[[2,2,8,8]])
assert len(calls)==1 and calls[0]==(20,30,3) and raw[0][1]=='provider'
assert c.metrics['fallback_reason']=='unsupported_provider'
assert c.metrics['full_frame_input'] and c.metrics['coverage_verified'] is False
print(json.dumps({'installed_path':True,'page_feature_pages':len(a.pages),
    'visual_references':len(b.references),'recipient_lifecycle_rules':len(lifecycle_rules()),'page_ocr_imported':True,
    'page_ocr_unknown_provider_single_full_fallback':True}))
"""
            probe=subprocess.run([sys.executable,'-c',code],cwd=tmp,env=env,check=True,
                text=True,encoding='utf-8',capture_output=True,timeout=30)
            result=json.loads(probe.stdout)
    after=source_hashes()
    changed=[n for n in sorted(set(before)|set(after)) if before.get(n)!=after.get(n)]
    assert not changed,changed
    receipt={'version':'0.70.0','passed':True,'verified_at':time.time(),
        'wheel':wheel.relative_to(ROOT).as_posix(),'wheel_sha256':hashlib.sha256(wheel.read_bytes()).hexdigest(),
        'assets_checked':len(expected),'isolated_import':result,'offline_build':True,
        'private_runtime_packaged':False,'game_actions':0,'chat_requests':0,
        'source_sha256':before,'source_sha256_after':after,'source_drift':changed,
        'runner_sealed':True,'python_files_checked':len(python_files),
        'elapsed_seconds':time.perf_counter()-started}
    with (ROOT/'PACKAGE_0.70_VERIFICATION.json').open('x',encoding='utf-8') as stream:
        json.dump(receipt,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'passed':True,'assets_checked':len(expected),'isolated_import':result}))


if __name__=='__main__':main()
