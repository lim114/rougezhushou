"""Current snapshot declarations, qualified before shared environment arithmetic."""
import math
from rouge.data_ref import current_battle_reference as model
from rouge.engine.enemy_environment import EnemyReferenceError, apply_fixed_environment, fixed_stage_modifiers


def qualify_current(result):
    packet = model.packet()
    if packet is None:
        return None
    stage = packet['version']['current']['details']['stages'].get(result['id'])
    if stage is None:
        return None
    key = 'levels/' + stage['levelId'].lower() + '.json'
    level = packet['inputs']['levels'][key]
    profiles = {str(row['grade']): {k: row[k] for k in ('grade', 'modeDifficulty', 'bossValue', 'ruleDesc', 'addDesc')}
                for row in packet['version']['current']['details']['difficulties'] if row['modeDifficulty'] == 'NORMAL'}
    difficulty_source = next(row for row in packet['version']['source']['records'] if row.get('role') == 'current')
    if (result['source_identity'] != packet['identity'] or result['level_key'] != key
            or result['source'] != packet['selection']['original_sources'][key]
            or result['stage'] != stage or result['level'] != level
            or result['difficulty_reference'] != profiles or result['difficulty_source'] != difficulty_source
            or result['enemies'] != model.enemy_records(level, packet)):
        return None
    return stage_environment_reference(result)


def stage_environment_reference(stage):
    """Project a freshly source-qualified stage into the environment calculator."""
    level = stage['level']
    preview = {'runes': level.get('runes') or [], 'global_buffs': level.get('globalBuffs') or [],
               'possible_enemies': stage['enemies']}
    return {'stage': stage['stage'], 'preview': preview,
            'stage_modifiers': fixed_stage_modifiers(stage['stage'], preview),
            'difficulty_profiles': stage['difficulty_reference']}


def damage_target(target):
    """Resolve a current level's qualified, indexed enemy for damage calculations."""
    from rouge.data_ref.current_enemy_traits import CORE_ATTRIBUTES, binding_sources
    source = model.packet()
    stage = model.stage_reference(target.get('stage_id'), prepared_packet=source)
    if stage is None or stage['source_identity'] != target.get('source_identity'):
        raise EnemyReferenceError('当前关卡资料已更新或不可用，请重新选择目标。')
    enemy = next((row for row in stage['enemies'] if row['key'] == target['current_reference']), None)
    if (enemy is None or enemy['id'] != target.get('enemy_id')
            or type(target.get('level')) is not int or enemy['level'] != target['level']):
        raise EnemyReferenceError('目标敌人身份与当前关卡引用不符，请重新选择。')
    if enemy['tier'] not in model.TIERS:
        raise EnemyReferenceError('当前目标的敌人类别仍待核对。')
    if enemy['use_db'] and not enemy['exact_database_level_present']:
        raise EnemyReferenceError('当前目标没有精确数据库等级，完整目标属性待核对。')
    explicit = enemy['declared_traits']['explicit_core_attributes']
    stats = {key: explicit.get(key) for key in CORE_ATTRIBUTES}
    if any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in stats.values()):
        raise EnemyReferenceError('当前目标缺少完整的固定属性，无法用于伤害计算。')
    raw = enemy['raw_binding']
    exact, inherited, _handbook = binding_sources(raw, source)
    writes = [row['enemyData'] for row in inherited] if exact else []
    writes.append(raw.get('overwrittenData') or {})
    for data in writes:
        weight = (data.get('attributes') or {}).get('massLevel')
        if weight and weight['m_defined'] is True:
            stats['massLevel'] = weight['m_value']
    return stage, enemy, stats, stage_environment_reference(stage)


def environment(reference, enemy, config, grade):
    if enemy['tier'] not in model.TIERS:
        return None, '这份当前引用的敌人类别尚未确认，未套用类别相关难度修正。'
    if enemy['use_db'] and not enemy['exact_database_level_present']:
        return None, '这份当前引用缺少精确数据库等级，不借用其它等级。'
    values = enemy['declared_traits']['explicit_core_attributes']
    keys = ('maxHp', 'atk', 'def', 'magicResistance')
    stats = {key: values.get(key) for key in keys}
    if any(type(value) not in (int, float) or not math.isfinite(value) or value < 0
           for value in stats.values()):
        return None, '这份当前引用尚无完整的四项明确属性，缺项不填零。'
    component = {'enemy_id': enemy['id'], 'level_type': enemy['tier'],
                 'stats': stats,
                 'steps': [], 'pending': [], 'damage_factor': 1}
    apply_fixed_environment(component, reference['stage'], reference['preview'],
        {'value': grade}, config.get('zone'), difficulty_profiles=reference['difficulty_profiles'],
        stage_modifiers=reference['stage_modifiers'])
    return component, None
