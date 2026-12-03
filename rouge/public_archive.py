"""Licensed public aggregate/reference data. Fixed GETs; never accepts private uploads."""
from .core.resources import PROJECT
from .data_ref.knowledge_store import public_bytes
from datetime import datetime,timezone
from hashlib import sha256
from copy import deepcopy
import json,urllib.request,math
from .expansion_reference import _plain
SITE='https://www.lubiao.wiki'
URLS={'archive':SITE+'/data/archives/blackstream.json','events':SITE+'/data/foundation-floors-rogue_6.json'}
DEFAULT=PROJECT/'research/public-reference-391/snapshot.json'

def normalize(archive,events,provenance):
    if archive.get('schemaVersion')!=2 or archive.get('archive',{}).get('topicId')!='rogue_6':raise ValueError('藏品资料包与主题不符。')
    if events.get('schemaVersion')!=1 or events.get('topicId')!='rogue_6':raise ValueError('事件资料包与主题不符。')
    items={}
    for row in archive['classifier']['items']:
        identity=row.get('itemId')
        if identity and identity not in items:items[identity]={'id':identity,'name':row['name'],'effect':row.get('rawEffect')or'','icon':(row.get('topicItem')or{}).get('iconId')}
    versions={'base':archive['pools']['pools'],**archive['pools'].get('dataVersions',{})};pools={}
    for version,rows in versions.items():
        pools[version]=[]
        for row in rows:
            for item in row.get('memberItems',[]):
                items.setdefault(item['itemId'],{'id':item['itemId'],'name':item['name'],'effect':item.get('usage')or'','icon':None})
            pools[version].append({key:deepcopy(row[key])for key in ('id','name','collectibles','description','poolKind','nodeBindings','usageChannels','sourceReferences','observedDistribution','frequencyColumns')if key in row})
    result={'schema':'rouge-public-archive-v1','provider':'路标档案馆','provenance':provenance,'retrieved_at':datetime.now(timezone.utc).isoformat(),'default_version':archive['pools'].get('defaultVersionId'),'versions':pools,'items':items,'events':deepcopy(events),'version_applicability':'来源未声明DLC2覆盖；不能视为当前版本完整资料。'}
    result['versioned_collectibles']=deepcopy(archive['classifier'].get('versionedCollectibles',{}))
    validate(result);return result

def validate(data):
    if data.get('schema')!='rouge-public-archive-v1':raise ValueError('不支持的公开资料格式。')
    if not isinstance(data.get('items'),dict)or not isinstance(data.get('versions'),dict):raise ValueError('资料目录缺失。')
    if len(data['items'])>5000:raise ValueError('物品数量异常。')
    for version,rows in data['versions'].items():
        if not isinstance(version,str)or not isinstance(rows,list)or len(rows)>1000:raise ValueError('资料范围异常。')
        seen=set()
        for row in rows:
            if not isinstance(row.get('id'),str)or row['id']in seen or not isinstance(row.get('name'),str):raise ValueError('藏品池标识无效或重复。')
            seen.add(row['id'])
            if not isinstance(row.get('collectibles'),list)or any(not isinstance(i,str)for i in row['collectibles']):raise ValueError('藏品池成员异常。')
    from .public_compendium import validate as validate_compendium
    validate_compendium(data.get('versioned_collectibles',{}))
    events=data.get('events',{})
    if events.get('topicId')!='rogue_6'or not isinstance(events.get('floors'),list)or not isinstance(events.get('specialLayers'),list):raise ValueError('事件层数资料缺失。')
    return data

def fetch():
    values={};proof={}
    for kind,url in URLS.items():
        request=urllib.request.Request(url,headers={'User-Agent':'rougezhushou-public-reader/1.0','Accept':'application/json'})
        with urllib.request.urlopen(request,timeout=20)as response:
            if response.geturl()!=url:raise ValueError('公开资料地址发生跳转，请重新核对。')
            raw=response.read(6000001)
        if len(raw)>6000000:raise ValueError('公开资料包过大。')
        values[kind]=json.loads(raw);proof[kind]={'url':url,'sha256':sha256(raw).hexdigest(),'bytes':len(raw)}
    return normalize(values['archive'],values['events'],proof)

def decode(raw):
    from .public_compendium import complete
    data = validate(json.loads(raw))
    return data if 'versioned_collectibles' in data else complete(data)


def load(path=DEFAULT):
    return decode(public_bytes(path).decode('utf8'))

def pool_rows(data,version,query=''):
    from .public_compendium import resolve,item
    needle = query.strip().casefold()
    pools = data['versions'].get(version, [])
    if not needle:
        return list(pools)
    docs = resolve(data, version)
    member_text = {}
    matches = []
    for pool in pools:
        parts = []
        for identity in pool['collectibles']:
            if identity not in member_text:
                record = item(data, identity, docs)
                member_text[identity] = record.get('name', identity) + ' ' + record.get('effect', '')
            parts.append(member_text[identity])
        text = ' '.join((pool['name'], pool.get('description') or '', ' '.join(parts)))
        if needle in text.casefold():
            matches.append(pool)
    return matches

def distributions(pool):
    # Separate overlapping observations; do not add counts or mix denominators.
    rows=[]
    if pool.get('observedDistribution'):rows.append(('summary','来源汇总',pool['observedDistribution']))
    for key,row in pool.get('frequencyColumns',{}).items():
        if row.get('status')=='observed'and row.get('observedDistribution'):rows.append((key,{'autobattle':'自动战斗样本','blackflow-archive-cumulative':'归档累计样本'}.get(key,key if any('\u4e00'<=c<='\u9fff'for c in key)else'其他来源样本 '+str(len(rows)+1)),row['observedDistribution']))
    return rows

def _frequency_fields(row, source_total, is_frequency):
    count = row.get('occurrenceCount')
    total = row.get('totalOccurrenceCount', source_total)
    rate = None
    if (is_frequency and
            type(count) is int and type(total) is int and 0 <= count <= total and total > 0):
        observed_rate = count / total
        reported = row.get('occurrenceRate', observed_rate)
        if isinstance(reported, (int, float)) and math.isfinite(reported) and math.isclose(
                reported, observed_rate, rel_tol=1e-6, abs_tol=1e-6):
            rate = observed_rate
    return {'count': count, 'total': total, 'rate': rate}


def member_frequency(pool, distribution, identity):
    if identity not in pool['collectibles']:
        return None
    # Like the full list's index, use the last observation for a repeated ID.
    row = next((r for r in reversed(distribution.get('members', [])) if r.get('itemId') == identity), {})
    return _frequency_fields(row, distribution.get('totalOccurrenceCount'),
                             distribution.get('interpretation') == 'observedFrequencyOnly')


def members(data,pool,distribution=None,*,version=None):
    from .public_compendium import resolve,item as described_item,effect_text
    docs=resolve(data,version) if version is not None else {}
    distribution = distribution or {}
    observed = {row.get('itemId'): row for row in distribution.get('members', [])}
    source_total = distribution.get('totalOccurrenceCount')
    is_frequency = distribution.get('interpretation') == 'observedFrequencyOnly'
    result=[]
    for identity in pool['collectibles']:
        item = described_item(data, identity, docs)
        frequency = _frequency_fields(observed.get(identity, {}), source_total, is_frequency)
        result.append({'id':identity,'name':item['name'],'effect':effect_text(item['effect']),
                       'icon':item.get('icon'), **frequency})
    return result

def event_rows(data,floor,treehole=False,query='',node_type=None):
    if type(floor)is not int or not 1<=floor<=6:raise ValueError('层数超出公开资料范围。')
    packet=data['events'];result=[]
    if treehole:
        layer=next((r for r in packet['specialLayers']if r.get('id')=='rogue_6:treehole'),None)
        if not layer or floor not in layer.get('entranceFloors',[]):return []
        groups=layer.get('eventsByEntranceFloor',{}).get(str(floor),{});rows=[(r,'树洞：按进入层数查询；仍需满足具体事件条件')for rs in groups.values()for r in rs]
    else:
        layer=next((r for r in packet['floors']if r.get('floor')==floor),None)
        if not layer:return []
        rows=[(r,'本层资料候选，仍需满足具体出现条件')for rs in layer['eventsByNodeType'].values()for r in rs]
        rows += [(r,'仅在生成对应节点且满足事件条件时可能出现'if r.get('floorRule')=='nodeTypeAvailable'else'探索开始奖励，不是普通节点候选')for r in layer.get('conditionalEvents',[])]
    needle = query.strip().casefold()
    for row,condition in rows:
        if node_type and row.get('classification')!=node_type:continue
        if needle not in (row['name']+' '+row['classification']).casefold():continue
        scenes=row.get('sceneIds',[]);identity=next((i for i in scenes if i.endswith('_enter')),scenes[0]if scenes else row['name'])
        entry = deepcopy(row)
        entry.update(id=identity, condition=condition, prerequisites=deepcopy(entry.get('prerequisiteEventIds', [])), actual_eligible=None)
        result.append(entry)
    return result
