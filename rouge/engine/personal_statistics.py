
from rouge.engine.statistics_samples import MEASURES, numeric_value
from rouge.engine.inventory_summary import complete_inventory, unique_archives
from rouge.data_ref.record_flags import active_record


def statistics(records, relic_id=None):
    records = unique_archives(records)
    result = {'archive_count': len(records), 'measures': {},
              'outcomes_observed': False, 'relic': None}
    for key,name in MEASURES.items():
        values = []
        for record in records:
            value=numeric_value(record['state'],key)
            if value is not None:
                values.append(value)
        result['measures'][key] = {'name': name, 'sample_count': len(values),
                                   'missing_count': len(records) - len(values),
                                   'mean': sum(values) / len(values) if values else None}
    if relic_id is not None:
        from rouge.data_ref.catalog import catalog
        if relic_id not in catalog()['relics']:
            raise ValueError('所选收藏品不在固定资料中。')
        eligible = [record['state'] for record in records if complete_inventory(record['state'])]
        held = sum(active_record(state.get('relics', {}).get(relic_id, {'held': False}), 'held') for state in eligible)
        result['relic'] = {'id': relic_id, 'name': catalog()['relics'][relic_id]['name'],
                           'sample_count': len(eligible), 'held_count': held,
                           'excluded_incomplete_count': len(records) - len(eligible),
                           'fraction': held / len(eligible) if eligible else None}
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
    lines += ['', '未读值不会按0计入。没有胜负、最终结算和完整过程依据，不显示胜率、最终收益或全程获得率。',
              '不同游戏版本、个人选择与读取误差可能影响这些记录；不能代表全体玩家或分队强弱。',
              '只在本机计算与显示，不上传这些记录。']
    return '\n'.join(lines)
