
from rouge.data_ref.run_settings import difficulty_value
from rouge.storage.shop_memory import qualified
from copy import deepcopy
from rouge.core.formatting import observation_time

EVENT_LABELS = {
    'config_updated': '对局信息更新',
    'node_content_seen': '读到节点详情',
    'resource_updated': '读到资源数量',
    'inventory_changed': '收藏品清单变化',
    'relic_confirmed': '确认持有收藏品',
    'tool_confirmed': '确认持有战术道具',
    'relic_no_longer_held': '确认不再持有收藏品',
    'tool_no_longer_held': '确认不再持有战术道具',
    'classification_corrected': '干员标记核对',
    'recruitment_changed': '干员招募来源更新',
    'char_buffs_updated': '干员定向强化更新',
    'operator_updated': '干员培养信息更新',
    'operator_no_longer_present': '确认干员离队',
    'map_layout_changed': '地图布局变化',
    'map_confirmed': '读到地图模板',
    'map_position_updated': '读到地图位置',
    'map_node_passed': '确认经过节点',
    'map_node_revealed': '读到节点类型',
    'map_node_content_confirmed': '确认节点详情关联',
    'floor_resources_read': '读到区域资源快照',
    'shop_items_read': '读到商店商品名称',
    'relic_variant_corrected': '收藏品变体核对',
    'state_flag_reconfirmed': '持有或在队标记核对',
}


def history_rows(state):
    """Keep stable saved order, even when timestamps tie or are unavailable."""
    raw = state.get('history', [])
    if not isinstance(raw, list):
        return []
    rows = []
    for index,event in enumerate(raw):
        if isinstance(event, dict):
            kind = event.get('kind')
            label = EVENT_LABELS.get(kind, '其他读取记录') if isinstance(kind, str) else '其他读取记录'
            rows.append({'index':index,'event':deepcopy(event),'label':label,'time':observation_time(event.get('at'))})
    return rows


def event_text(row):
    from rouge.data_ref.catalog import catalog, operator_profiles, tactical_tools
    event = row['event']
    kind = event.get('kind')
    if not isinstance(kind,str):kind=''
    lines = [row['label'], row['time']]
    title = event.get('title')
    if isinstance(title, str):
        lines.append('读到的名称：' + title)
    identity = event.get('id')
    if isinstance(identity, str):
        source = (operator_profiles() if kind.startswith(('operator_', 'recruitment_', 'char_buffs_', 'classification_'))
                  else tactical_tools() if kind.startswith('tool_')
                  else catalog()['relics'])
        name = source.get(identity, {}).get('name')
        lines.append('对应条目：' + (name or '固定资料未找到对应名称'))
    if kind == 'config_updated':
        field_key=event.get('field')
        if not isinstance(field_key,str):field_key=None
        field = {'difficulty': '保密等级', 'squad': '分队', 'zone': '所在区域'}.get(field_key, '对局信息')
        current = event.get('current')
        if isinstance(current, dict):
            if field_key=='difficulty':
                value=difficulty_value(current)
            else:
                value=current.get('name')
                if not isinstance(value,str):value=None
            lines.append(field + '：' + (str(value) if value is not None else '尚未核验'))
            if field_key=='difficulty' and value is None and type(current.get('value'))is int:
                lines.append(f'这条记录写有{current["value"]}；超出固定资料或模式尚未核对，不按已核验等级使用。')
    if kind=='shop_items_read':
        items=qualified(event)
        lines+=['','当时确认读到的商品：'+('、'.join(r['name']for r in items)if items else'原记录暂时无法核对'),
            '这是部分商品名称，不代表已经买下、仍在出售或完整商店库存。']
    lines += ['', '这是助手当时读到的记录，不是完整游戏日志。',
              '没有记录的步骤、奖励、胜负和结算不会补写；相邻记录不代表因果关系。']
    return '\n'.join(lines)
