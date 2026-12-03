"""Offline same-cultivation module upgrades from existing verified token rules."""
from copy import deepcopy

from rouge.data_ref.catalog import catalog,operator_attributes
from rouge.engine.summons import (module_rules,module_reference,token_attributes,_concurrent_limit,
                      token_cost_reference)
from rouge.engine.token_counts import token_count_reference

STAT_FIELDS=('hp','attack','defense','resistance','deployment_cost','interval')


def compare_token_module(operator,cultivation,module_id=None):
    profile=catalog()['operators'][operator]
    # Only the current cultivation is consumed; unrelated combat/state data is opaque.
    allowed=('elite','level','trust','potential')
    training={k:deepcopy(v) for k,v in cultivation.items() if k in allowed}
    operator_attributes(operator,**training)
    module=next((m for m in profile['modules'] if m['id']==module_id),None)
    if module_id is not None and module is None:raise ValueError('模组不属于当前干员。')
    return _compare_token_module(operator,profile,training,module_id,module)


def _compare_token_module(operator,profile,training,module_id,module):
    """Build from owned, validated cultivation and already resolved equipment."""
    training.setdefault('elite',2)
    if training.get('level') is None:training['level']=profile['phases'][training['elite']]['max_level']
    cultivation=(training['elite'],training['level'])
    base_scenario={'operator':operator,**training,'module_id':None,'module_level':0}
    upgrades=[]
    if module:
        unlocked=training['elite']>=module['unlock_elite'] and training['level']>=module['unlock_level']
        upgrades=[(level,{**base_scenario,'module_id':module_id,'module_level':level},unlocked)
                  for level in range(1,len(module['levels'])+1)]
    tokens=[]
    for identity,token in profile.get('tokens',{}).items():
        base_stats=token_attributes(profile,base_scenario,identity,cultivation=cultivation)
        base={k:base_stats[k] for k in STAT_FIELDS}
        rule=next((r for r in module_rules().values() if r['operator']==operator and r['token_id']==identity),None)
        base_counts=token_count_reference(profile,base_scenario,identity,cultivation=cultivation)
        base['held_limit']=base_counts['held_limit'] if base_counts else rule['base_held_limit'] if rule else None
        base['concurrent_limit']=_concurrent_limit(profile,base_scenario,identity,base_counts)
        stages=[{'module_level':0,'state':'base','values':base,'differences':{},'verified_fields':list(STAT_FIELDS),
            'source':None,'count_reference':deepcopy(base_counts)}]
        for level,scenario,unlocked in upgrades:
            reference=module_reference(profile,scenario,identity,cultivation=cultivation)
            cost_reference=token_cost_reference(profile,scenario,identity,cultivation=cultivation)
            stats=token_attributes(profile,scenario,identity,
                                   module_references=(reference,cost_reference),cultivation=cultivation)
            reference=stats.get('module_reference')
            counts=token_count_reference(profile,scenario,identity,cultivation=cultivation) if unlocked else None
            # Known effects are a partial projection. Do not treat a missing
            # rule as zero effect or inherit an operator's equipment stats.
            verified = {}
            if reference:
                verified['hp'] = stats['hp']
            if reference or cost_reference:
                verified['deployment_cost'] = stats['deployment_cost']
            differences = {key: value - base[key] for key, value in verified.items()}
            limits = counts or reference
            if limits:
                for key in ('held_limit', 'concurrent_limit'):
                    value = limits[key]
                    verified[key] = value
                    if base[key] is not None and value is not None:
                        differences[key] = value - base[key]
            values = dict.fromkeys(base)
            values.update(verified)
            state='locked' if not unlocked else 'partial_reference' if verified else 'unverified'
            stages.append({'module_level':level,'state':state,'values':values,
                'verified_fields':sorted(verified),
                'differences':differences,
                'source':deepcopy(reference or cost_reference),'count_reference':deepcopy(counts)})
        tokens.append({'token_id':identity,'name':token['name'],'stages':stages,
                       'actual_presence':None,'actual_alive_seconds':None})
    return {'operator':operator,'operator_name':profile['name'],'cultivation':training,
        'module_id':module_id,'module_name':module['name'] if module else None,'tokens':tokens,
        'scope':'same_cultivation_known_token_module_fragments',
        'notes':['各列使用相同精英和等级；基础列仅为独立实体的培养参数，不证明召唤资格、实际在场或技能覆盖。',
                 '升级列只展示已核验的模组效果片段；未接入的属性与数量限制保持未知，不表示模组没有效果。',
                 '数量行只计入对应来源已核验的潜能隐藏天赋；技能、藏品、分队和未知模组效果不在本表叠加，本体培养加成不会自动流入独立实体。',
                 '库存与每类在场上限各自列出，不推算地块、全局部署位或实际数量。',
                 '沿用项目固定版本资料；当前游戏热更新、完整面板、实际创建与退出仍需独立核验。']}
