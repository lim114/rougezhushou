"""Fixed HP/ATK modifiers from the pinned topic and native prefab evidence."""

from collections import defaultdict
from math import prod

from rouge.data_ref import expansion_reference
from rouge.data_ref.knowledge_store import data_json


# The native HP/ATK prefabs load a FINAL_SCALER from each independent
# global_buff_normal instance. The pinned topic supplies values and selectors.
_SCALERS = {
    'enemy_max_hp_down': ('max_hp', 'maxHp'),
    'enemy_atk_down': ('atk', 'atk'),
}
_UNCOUNTED = {
    'enemy_def_down': '减防组合待核验',
    'enemy_move_speed_down': '移速修正未计入四项面板',
    'rogue_2_enroll_3_difficulty_18': '登场减伤仅作参考',
    'rogue_6_enemy_hp_savage': '居民关卡生命修正及其组合待核验',
    'rogue_6_enemy_prob_max_hp': '随机出生生命仅作参考',
    'rogue_6_enemy_layer_multi': '追猎层数修正仅作参考',
    'rogue_6_enemy_ep_break_fix[dark]': '元素损伤触发修正仅作参考',
    'rogue_6_enemy_ep_break_fix[fire]': '元素损伤触发修正仅作参考',
    'rogue_6_enemy_ep_break_fix[water]': '元素损伤触发修正仅作参考',
}


def relic_reference(held_relics):
    """Resolve the declared inventory once for a stage forecast."""
    if not held_relics:
        return (), (), None
    source = expansion_reference.packet()
    if source is None:
        return (), ('持有藏品的固定资料暂不可用，藏品数值未计入。',), None
    native = data_json('native-relic-reference')
    evidence = {
        'topic_commit': expansion_reference.NEW_COMMIT,
        'topic_identity': source['source_identity'],
        'native_prefab_sha256': native['hp_prefab_summary_sha256'],
        'native_base_version': native['base_version'],
        'composition': 'independent_final_scalers',
    }
    details = source['current']['details']
    rules, pending = [], []
    for relic_id in dict.fromkeys(held_relics):
        relic = details['relics'].get(relic_id)
        if relic is None:
            continue
        name = details['items'][relic_id]['name']
        for index, buff in enumerate(relic['buffs']):
            board = {row['key']: row for row in buff['blackboard']}
            template = (board.get('key') or {}).get('valueStr')
            if template in _UNCOUNTED:
                pending.append(f'{name}：{_UNCOUNTED[template]}。')
            if buff['key'] != 'global_buff_normal' or template not in _SCALERS:
                continue
            operand, stat = _SCALERS[template]
            selector_key = 'selector.enemy' if stat == 'atk' else 'selector.enemy_level_type'
            selector = (board.get(selector_key) or {}).get('valueStr')
            allowed = 'enemy_2137_shsdgo' if stat == 'atk' else 'ELITE'
            fields = {'key', operand} | ({selector_key} if selector is not None else set())
            if (len(board) != len(buff['blackboard']) or set(board) != fields
                    or selector not in (None, allowed)):
                pending.append(f'{name}：敌人修正的目标或参数待核验。')
                continue
            value = board[operand]['value']
            factor = 1 + value if value < 0 else value
            rules.append((relic_id, stat, factor, selector, index))
    return rules, tuple(dict.fromkeys(pending)), evidence


def apply_relic_reference(item, enemy, reference):
    rules, pending, evidence = reference
    item['pending'].extend(pending)
    if item['environment_component'] is None:
        return
    factors, attributes, sources = defaultdict(list), defaultdict(list), []
    for relic_id, stat, factor, selector, index in rules:
        if selector is not None and selector != enemy['id' if stat == 'atk' else 'tier']:
            continue
        factors[stat].append(factor)
        attributes[relic_id].append(stat)
        sources.append({'relic_id': relic_id, 'buff_index': index, 'stat': stat, 'factor': factor})
    if not factors:
        return
    combined = {stat: prod(values) for stat, values in factors.items()}
    for stat, factor in combined.items():
        item['environment_component'][stat] *= factor
    item['applied_relics'] = tuple(attributes)
    item['applied_relic_attributes'] = {key: tuple(value) for key, value in attributes.items()}
    item['steps'].append({'label': '持有藏品的已核验固定修正', 'factors': combined,
                          'evidence': {**evidence, 'source_buffs': sources}})
