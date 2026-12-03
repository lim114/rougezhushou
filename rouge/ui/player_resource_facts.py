"""Player-facing counts: read quantities, qualified members and missing data differ."""
from rouge.data_ref.record_flags import active_record, record_flag
from rouge.data_ref.resource_history import numeric_read,read_capacity
from rouge.core.formatting import observation_time


def count(value):
    return value if type(value) is int and numeric_read(value) else None


def inventory_summary(state, *, kettle_quantity=...):
    summary, _ = inventory_reading(state, kettle_quantity=kettle_quantity)
    return summary


def relic_flags(state):
    return {rid: record_flag(row, 'held') for rid, row in state.get('relics', {}).items()}


def inventory_reading(state, *, kettle_quantity=..., held_flags=None):
    from rouge.data_ref.relic_quantities import kettle_copies
    if held_flags is None:
        held_flags = relic_flags(state)
    tool_flags = {tid: record_flag(row, 'held') for tid, row in state.get('tactical_tools', {}).items()}
    relics = sum(flag is True for flag in held_flags.values())
    copies = kettle_copies(state, held_by_kind=(held_flags, tool_flags)) if kettle_quantity is ... else kettle_quantity
    if copies is not None:relics+=copies-1
    tools = sum(flag is True for flag in tool_flags.values())
    total = count(state.get('relic_count'))
    unknown = None in held_flags.values() or None in tool_flags.values()
    complete = (state.get('inventory_verified') is True and total is not None
                and relics + tools == total and not unknown)
    # The game badge includes tools. Subtract them only after a full match.
    expected_relics = total - tools if complete else total if tools == 0 and not unknown else None
    return {'relics': relics, 'tools': tools, 'total': total,
            'complete': complete, 'expected_relics': expected_relics}, copies


def resource_rows(state, *, inventory=None):
    if inventory is None:
        inventory = inventory_summary(state)
    known = inventory['relics'] + inventory['tools']
    total = inventory['total']
    visible = (str(total) if inventory['complete'] else '待核对' if total is not None and known > total
               else f'{known}/{total}' if total is not None
               else f'已读{known}' if known else '未读')
    status = '已核对完整' if inventory['complete'] else '清单尚未核对完整'
    rows = [{'key': 'items', 'name': '藏品/道具', 'value': visible,
        'note': f"已确认收藏品{inventory['relics']}件、战术道具{inventory['tools']}件；"
                + (f'游戏底部合计最近读到{total}件。' if total is not None else '游戏底部合计未读。')
                + status + '。点击查看收藏品。'}]
    resources = state.get('resources', {})
    parts = resources.get('parts_count') or {}
    amount = parts.get('value')
    known = numeric_read(amount)
    capacity = read_capacity(parts.get('capacity'), amount if known else None)
    value = f'{amount:g}' if known else '未读'
    if known and capacity is not None:
        value += '/' + str(capacity)
    rows.append({'key': 'parts', 'name': '零件箱', 'value': value,
        'note': '本局最近已读零件数量；容量只在已读且不小于数量时显示。'
                '具体成员和剩余次数未完整读取；点击查看零件资料。'})
    crew = sum(active_record(r, 'present') for r in state.get('operators', {}).values())
    crew_total = count(state.get('crew_count'))
    crew_value = ('待核对' if crew_total is not None and crew > crew_total
                  else str(crew_total) if crew == crew_total else f'{crew}/{crew_total}'
                  if crew_total is not None else f'已读{crew}' if crew else '未读')
    rows.append({'key': 'crew', 'name': '干员', 'value': crew_value,
        'note': f'已确认在队{crew}名；' + (f'已读队伍总数{crew_total}名。' if crew_total is not None else '队伍总数未读。')
                + '不是可携带或可部署人数；点击查看本局队伍。'})
    rows.extend(hud_rows(resources))
    return rows


def hud_rows(resources):
    from rouge.data_ref.relic_counter_semantics import RESOURCE_LABELS
    rows = []
    for key in ('life', 'shield', 'command', 'hope', 'gold', 'action', 'valuation'):
        record = resources.get(key) or {}
        amount = record.get('value')
        known = numeric_read(amount)
        value = f'{amount:g}' if known else '未读'
        meaning = ''
        if key in ('life', 'hope') and known:
            capacity = read_capacity(record.get('capacity'), amount)
            if capacity is not None:
                value += '/' + str(capacity)
                meaning = '当前值/上限。'
        rows.append({'key': key, 'name': RESOURCE_LABELS[key], 'value': value,
            'note': meaning + '本局最近读到的数值。' + observation_time(record.get('captured_at'))
                    + '；未读不代表零，不使用分队或藏品推算，也不是所选历史层当时数值。'})
    return rows
