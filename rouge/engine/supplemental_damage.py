"""Qualified target DEF/penetration and single damage-scale references."""
from rouge.data_ref.relic_matching import mechanics


def supported_damage(rule):
    return bool(rule.get('_verified_rule') and not rule.get('token_only') and (
        rule['kind']=='enemy_def_delta' or
        rule['kind']=='defense_penetration' and rule.get('relic_id')=='rogue_6_from_relic_5' or
        rule['kind']=='damage_taken' and rule.get('source_buff_key')=='global_buff_stack_base_one'
            and rule.get('damage_type') in ('physical','magic','true')))


def damage_reference(scenario,selected,records):
    """Calculate target modifiers from already qualified damage effects."""
    penetration=sum(r['value'] for r in selected if r['kind']=='defense_penetration')
    pending_defense=[];warnings=[]
    for record in records:
        data=mechanics()
        entry=data['relics'].get(record['id']) or data['char_buffs'].get(record['id'])
        if entry and (record['pending'] or record['missing_conditions']) and any(e['kind']=='enemy_def_delta' for e in entry['effects']):
            pending_defense.append(record['name'])
    factors={}
    from rouge.data_ref.relic_damage_factors import source_factor,EVIDENCE
    from rouge.engine.enemy_environment import damage_factor
    compositions={}
    for dtype in ('physical','magic','true'):
        type_rules=[r for r in selected if r['kind']=='damage_taken' and r['damage_type']==dtype]
        ordinary=source_factor(type_rules,dtype)
        factors[dtype]=None if ordinary is None else ordinary*damage_factor(scenario,dtype)
        if ordinary is None:warnings.append('同类型来源不在已核验预处理合并白名单；'+dtype+'伤害组合未知。')
        if len({r['relic_id'] for r in type_rules})>1 and ordinary is not None:
            compositions[dtype]={'factor_parameter':ordinary,'source_ids':[r['relic_id'] for r in type_rules],
                'composition':'same-prefab base-one blackboard merge','evidence':EVIDENCE,
                'native_source_order_verified':False,'native_runtime_verified':False,
                'numeric_precision':'parameter arithmetic; native float32 acquisition order not assumed'}
    return {'damage_composition_reference':compositions,
        'effective_target_defense':None if pending_defense else scenario['enemy_defense']*max(0,1-penetration),
        'penetration_ratio':penetration,'damage_factors':factors,'pending_defense':pending_defense,'warnings':warnings}


def apply_damage_reference(result,reference):
    damage_types={'物理伤害':'physical','期望伤害':'physical','法术伤害':'magic'}
    for row in result['rows']:
        dtype=damage_types.get(row['unit'])
        if dtype is None:continue
        factor=reference['damage_factors'][dtype]
        row['value']=(None if factor is None or dtype=='physical' and reference['pending_defense'] else
                      row['value']*factor if row['value'] is not None else None)
        if row['declared_total_applicable']:
            row['declared_total']=row['value']*result['preview']['count'] if row['value'] is not None else None
