"""Resolve an explicit stage enemy; never infer enemy identity from a boss stage."""
from rouge.data_ref.knowledge_store import cached_table, data_json
import json,math
from rouge.data_ref.catalog import catalog,stage_previews
from rouge.data_ref.run_settings import config_data

class EnemyReferenceError(ValueError):
    """The declared enemy, region or fixed source cannot support this reference."""


@cached_table
def difficulty_rules():
    return data_json('enemy-difficulty-rules')

def damage_factor(scenario,dtype):
    return scenario.get('_run_damage_factor',1)*scenario.get('_enemy_type_factors',{}).get(dtype,1)

def fixed_stage_modifiers(stage, preview):
    modifiers = []
    known_ids = None
    for rune in preview['runes']:
        if rune['difficultyMask'] not in (stage['difficulty'],'ALL'):continue
        if rune['key']=='enemy_attribute_mul':
            if rune['professionMask']!=1023 or rune['buildableMask']!='ALL':
                modifiers.append((None, None, '关卡属性修正的目标范围尚未覆盖。'));continue
            selectors=[b for b in rune['blackboard'] if b['key']=='enemy']
            selector = None
            if selectors:
                selector=selectors[0].get('valueStr') if len(selectors)==1 else None
                if known_ids is None:
                    known_ids = {e['id'] for e in preview['possible_enemies']}
                if not isinstance(selector,str) or selector not in known_ids:
                    modifiers.append((None, None, '关卡属性修正的敌人选择器尚未覆盖。'));continue
            keys={'atk':'atk','def':'def','max_hp':'maxHp','magic_resistance':'magicResistance'}
            values={keys[b['key']]:b['value'] for b in rune['blackboard'] if b['key'] in keys}
            note = '关卡存在未覆盖的属性修正字段。' if len(values) != len(rune['blackboard']) - len(selectors) else None
            modifiers.append((selector, values, note))
        elif rune['key'] != 'level_hidden_group_enable':
            modifiers.append((None, None, '关卡脚本修正待核验：'+rune['key']))
    if preview['global_buffs']:
        modifiers.append((None, None, '关卡全局脚本效果尚未逐项计算。'))
    return modifiers

def apply_fixed_environment(enemy,stage,preview,difficulty,zone,*,difficulty_profiles=None,stage_modifiers=None):
    """Apply the shared documented fixed modifiers to an already qualified enemy."""
    stats=enemy['stats'];record={'id':enemy['enemy_id'],'level_type':enemy['level_type']}
    def multiply(label,values):
        for key,value in values.items():
            if stats.get(key) is not None:stats[key]*=value
        enemy['steps'].append({'label':label,'factors':values})
    if stage_modifiers is None:
        stage_modifiers = fixed_stage_modifiers(stage, preview)
    for selector, factors, note in stage_modifiers:
        if selector is not None and selector != enemy['enemy_id']:
            continue
        if note:
            enemy['pending'].append(note)
        if factors is not None:
            multiply('关卡 '+stage['difficulty'], dict(factors))
    if difficulty:
        grade=difficulty['value']
        rules=difficulty_rules()
        low=rules['exclusive_low_grades'].get(str(grade))
        if low:
            multiply('当前低难度独立减益（不累计）',low)
            enemy['steps'][-1]['evidence']={k:rules[k] for k in ('source_url','verification','source_note')}
        if grade>=5:multiply('保密等级5+生命',{'maxHp':1.3})
        if grade>=8 and record['level_type'] in ('ELITE','BOSS'):multiply('保密等级8+精英/领袖攻击',{'atk':1.15})
        if grade>=11 and record['level_type']=='BOSS':
            enemy['damage_factor']=.8
            enemy['steps'].append({'label':'保密等级11+领袖受伤降低20%','damage_factor':.8})
        for rule in rules['enemy_thresholds']:
            if grade>=rule['grade'] and record['id']==rule['enemy_id']:
                multiply('保密等级'+str(rule['grade'])+'+专属属性',rule['factors'])
                enemy['steps'][-1]['evidence']={k:rules[k] for k in ('source_url','verification','source_note')}
                enemy['pending'].append(rule['pending'])
        profiles=config_data()['difficulties']if difficulty_profiles is None else difficulty_profiles
        rate=profiles[str(grade)]['bossValue']/100
        if zone and not isinstance(zone,dict):
            raise EnemyReferenceError('本局区域配置需要对象。')
        main=(zone or {}).get('main_zone_index')
        try:
            known_zone=bool(zone) and zone.get('id') in config_data()['zones']
        except TypeError:
            raise EnemyReferenceError('本局区域ID不能用于固定区域查询。') from None
        if known_zone and zone['id'].split('_')[1].isdigit():
            # zone_4 and zone_4_1 are the same main-region depth.
            main=int(zone['id'].split('_')[1])
        if rate and isinstance(main,int) and not isinstance(main,bool) and main in range(1,7):multiply('区域增长（主区域含第1层，黑潭不新增层数）',{'maxHp':(1+rate)**main,'atk':(1+rate)**main})
        elif rate:enemy['pending'].append('主区域深度尚未确认，未套用区域增长。')
    else:enemy['pending'].append('本局保密等级尚未确认，未套用难度修正。')
    if record['level_type'] not in ('NORMAL','ELITE','BOSS'):enemy['pending'].append('敌人类别未确认。')

def resolve_enemy(scenario,resolution,*,panel_only=False,difficulty_profiles=None,current=None):
    if type(panel_only) is not bool:raise ValueError('局外面板预览标记需要布尔值。')
    target=scenario.get('target_enemy')
    if current is not None:
        _resolve_current_target(scenario, resolution, target, current)
    elif target:
        _resolve_target(scenario, resolution, target, panel_only=panel_only, difficulty_profiles=difficulty_profiles)
    else:
        _manual_enemy_weight(scenario)


def _manual_enemy_weight(scenario):
    if scenario.get('operator')=='char_1015_aglna2' and 'enemy_weight' in scenario:
        weight=scenario['enemy_weight']
        if (not isinstance(weight,(int,float)) or isinstance(weight,bool)
                or not math.isfinite(weight) or not 0<=weight<=100 or weight!=int(weight)):
            raise ValueError('手动敌人重量必须是0到100之间的整数。')
        scenario['enemy_weight']=int(weight)
    else:scenario.pop('enemy_weight',None)


def _resolve_target(scenario, resolution, target, *, panel_only=False, difficulty_profiles=None):
    # Selected identity overrides the separate manual operator reference.
    scenario.pop('enemy_weight',None)
    if not isinstance(target,dict):raise EnemyReferenceError('目标敌人需要关卡、敌人ID及引用等级。')
    sid = target.get('stage_id')
    if not isinstance(sid, str):
        raise EnemyReferenceError('目标关卡没有固定敌人档案。')
    stage = catalog()['stages'].get(sid)
    preview = stage_previews().get(sid)
    if not stage or not preview:raise EnemyReferenceError('目标关卡没有固定敌人档案。')
    level = target.get('level')
    enemy_id = target.get('enemy_id')
    if isinstance(level, bool):
        raise EnemyReferenceError('目标敌人身份/等级必须与关卡引用唯一匹配。')
    candidates=[e for e in preview['possible_enemies'] if e['id']==enemy_id and e['level']==level]
    if len(candidates)!=1:raise EnemyReferenceError('目标敌人身份/等级必须与关卡引用唯一匹配。')
    from rouge.engine.enemy_panel import enemy_panel_reference
    # The unique fixed record has an integer lookup key. Preserve the caller's
    # historical integral float in the returned identity, never mutate it.
    record = candidates[0]
    panel = enemy_panel_reference(sid, enemy_id, int(record['level']))
    if not panel['compiled_database_result_available']:
        raise EnemyReferenceError('固定敌人构造来源不可用；useDb=true缺少精确等级或独立构造缺少覆盖，不允许用原字段投影进行伤害计算。')
    stats = dict(panel['attributes'])
    missing=[]
    for key in ('maxHp','atk','def','magicResistance'):
        value = stats.get(key)
        if value is None and panel_only:
            missing.append(key)
            continue
        if type(value) not in (int,float) or not math.isfinite(value) or value < 0:
            raise EnemyReferenceError('目标敌人属性不完整；未闭合字段不能填零。')
    enemy={**target,'name':record['name'],'stage_name':stage['name'],'stage_difficulty':stage['difficulty'],
        'level_type':record['level_type'],'reference_stats':dict(stats),'stats':stats,'steps':[],
        'damage_factor':1,'pending':[],'unknown_panel_fields':missing,'panel_only':panel_only,
        'source':config_data()['source_url'],
        'fixed_source_qualification':{'state':panel['source_state'],'source':panel['source'],
            'field_provenance':panel['field_provenance'],
            'construction_reference':panel['construction_reference'],
            'compiled_identity':panel['compiled_identity'],'actual_gameplay_verified':False}}
    resolution['enemy']=enemy
    # Preserve the raw attribute as a source field. This separate conditioned
    # source subtotal does not silently act as an actual dynamic stat.
    if sid=='ro6_e_3_6':
        from rouge.data_ref.battle_data import battle_data
        from rouge.data_ref.spawn_reference import movement_reference
        fixed_stage=battle_data()['stages'].get(sid)
        if fixed_stage is not None:
            component=movement_reference(fixed_stage,stats.get('moveSpeed')).get('conditional_native_movement')
            if component is not None:enemy['movement_source_reference']=component
    apply_fixed_environment(enemy,stage,preview,resolution.get('difficulty'),
        (scenario.get('run_config')or{}).get('zone'),difficulty_profiles=difficulty_profiles)
    _finish_target(scenario, resolution, target, enemy)


def _resolve_current_target(scenario, resolution, target, current):
    stage, record, stats, reference = current
    enemy = {**target, 'name': record['name'], 'stage_name': stage['name'],
             'stage_difficulty': stage['stage']['difficulty'], 'level_type': record['tier'],
             'reference_stats': dict(stats), 'stats': dict(stats), 'steps': [], 'pending': [],
             'damage_factor': 1, 'unknown_panel_fields': [], 'panel_only': False,
             'source': stage['source']['url']}
    resolution['enemy'] = enemy
    scenario.pop('enemy_weight', None)
    apply_fixed_environment(enemy, reference['stage'], reference['preview'], resolution.get('difficulty'),
                            (scenario.get('run_config') or {}).get('zone'),
                            difficulty_profiles=reference['difficulty_profiles'],
                            stage_modifiers=reference['stage_modifiers'])
    _finish_target(scenario, resolution, target, enemy)


def _finish_target(scenario, resolution, target, enemy):
    stats = enemy['stats']
    if enemy['enemy_id']=='enemy_2148_shorbb':
        rule=difficulty_rules()['orb_active'];mode=target.get('orb_mode','unknown')
        if isinstance(mode, str) and mode in rule['modes']:
            factor=rule['modes'][mode]
            enemy['type_factors']={'physical':factor,'magic':factor}
            scenario['_enemy_type_factors']=enemy['type_factors']
            enemy['steps'].append({'label':'源阶方全程行动模式；所有伤害来源均'+('在目标占据列内' if mode=='active_same_column' else '在目标占据列外'),
                'type_factors':enemy['type_factors'],'evidence':{k:rule[k] for k in ('source_url','verification','source_note')}})
            resolution['notes'].append('源阶方使用明确选择的固定行动模式与统一来源列情景；未自动读取站位，不模拟激活、无敌、模式切换或混合来源列。')
        elif mode=='unknown':
            enemy['pending'].append('源阶方阶段和来源列未确认；当前数值仅为未套用自身减伤的参考，不是实际承伤估计。')
        else:raise EnemyReferenceError('源阶方行动情景无效。')
    # Identity-derived state wins over stale manual relic or operator options.
    scenario['enemy_defense']=stats['def'];scenario['enemy_resistance']=stats['magicResistance']
    weight=stats.get('massLevel')
    if isinstance(weight,(int,float)) and not isinstance(weight,bool) and math.isfinite(weight):
        scenario['enemy_weight']=weight
    elif scenario.get('operator')=='char_1015_aglna2':
        raise EnemyReferenceError('固定敌人重量档案缺失，无法选择重量天赋分支。')
    scenario['enemy_is_boss']=enemy['level_type']=='BOSS';scenario['enemy_level_type']=enemy['level_type']
    scenario['_run_damage_factor']=enemy['damage_factor']
    if enemy['unknown_panel_fields']:enemy['pending'].append('有证面板分项可显示；构造器未闭合字段仍未知，完整目标计算不可用。')
    resolution['pending'].extend(enemy['pending'])
    resolution['notes'].append('敌人候选不保证出场；当前以持续存活目标计算，未模拟敌人自身技能、阶段、阻挡/环境变化和实际死亡时刻。')
