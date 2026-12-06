from rouge.engine.statistics_samples import MEASURES, numeric_value, settlement_value
from rouge.data_ref.run_settlement import SETTLEMENT_MEASURES
from rouge.engine.inventory_summary import complete_inventory, unique_archives
from rouge.data_ref.catalog import catalog


def holding_rates(records, groups):
    """Count all-of-group matches in the same set of full inventory archives."""
    relics = catalog()['relics']
    for group in groups:
        if not 1 <= len(group) <= 4 or len(set(group)) != len(group):
            raise ValueError('请为每项统计选择 1 至 4 件不同收藏品。')
        if any(identity not in relics for identity in group):
            raise ValueError('所选收藏品不在固定资料中。')
    eligible = []
    for record in records:
        state = record['state']
        if complete_inventory(state):
            eligible.append({identity for identity, item in state.get('relics', {}).items()
                             if item.get('held', True)})
    count = len(eligible)
    rates = []
    for group in groups:
        held = sum(inventory.issuperset(group) for inventory in eligible)
        rates.append({'ids': group, 'names': [relics[identity]['name'] for identity in group],
                      'sample_count': count, 'held_count': held,
                      'excluded_incomplete_count': len(records) - count,
                      'fraction': held / count if count else None})
    return rates


def statistics(records, relic_id=None, *, attention=(), combination=(), include_manual=False):
    records = unique_archives(records)
    result = {'archive_count': len(records), 'measures': {},
              'outcomes_observed': False, 'relic': None, 'attention': [], 'combination': None}
    measures = {**MEASURES, **{key: name + '（手动记录）' for key, name in SETTLEMENT_MEASURES.items()}}
    for key, name in measures.items():
        if key in SETTLEMENT_MEASURES:
            readings = (settlement_value(record, key, include_manual)[0] for record in records)
        else:
            readings = (numeric_value(record['state'], key) for record in records)
        values = [value for value in readings if value is not None]
        result['measures'][key] = {'name': name, 'sample_count': len(values),
                                   'missing_count': len(records) - len(values),
                                   'mean': sum(values) / len(values) if values else None}
    if combination and not 2 <= len(combination) <= 4:
        raise ValueError('组合需选择 2 至 4 件不同收藏品。')
    singles = dict.fromkeys(((relic_id,) if relic_id is not None else ()) + tuple(attention))
    groups = [(identity,) for identity in singles]
    if combination:
        groups.append(tuple(combination))
    if groups:
        rows = holding_rates(records, groups)
        rates = {row['ids'][0]: row for row in rows[:len(singles)]}
        if relic_id is not None:
            row = rates[relic_id]
            result['relic'] = {'id': relic_id, 'name': row['names'][0],
                               'sample_count': row['sample_count'], 'held_count': row['held_count'],
                               'excluded_incomplete_count': row['excluded_incomplete_count'],
                               'fraction': row['fraction']}
        result['attention'] = [rates[identity] for identity in dict.fromkeys(attention)]
        if combination:
            result['combination'] = rows[-1]
    return result


def statistics_text(result):
    lines = [f'本机已归档{result["archive_count"]}局读取记录',
             '归档来自手动开始新局，不表示通关、失败或完整结算。']
    for row in result['measures'].values():
        mean = f'{row["mean"]:.2f}' if row['mean'] is not None else '未知'
        lines += ['', row['name'], f'平均数：{mean}；有效{row["sample_count"]}局，缺失{row["missing_count"]}局']
    row = result['relic']
    if row:
        fraction = f'{row["fraction"]:.1%}' if row['fraction'] is not None else '未知'
        lines += ['', row['name'] + ' · 归档时持有率：' + fraction,
                  f'持有{row["held_count"]}局 / 完整清单{row["sample_count"]}局；另有{row["excluded_incomplete_count"]}局清单不完整，未计入。',
                  '这是个人已记录样本的持有情况，不是掉落概率或抽取权重。']
    lines += ['', '未读值不会按0计入。玩家补录的结算分与实托邦可自行纳入。没有胜负实读数据，胜率、最终收益及全程获得率均未知。',
              '不同游戏版本、个人选择与读取误差可能影响这些记录；不能代表全体玩家或分队强弱。',
              '只在本机计算与显示，不上传这些记录。']
    return '\n'.join(lines)
