
from rouge.data_ref.record_flags import active_record
from rouge.engine.inventory_summary import complete_inventory
from copy import deepcopy
from rouge.engine.inventory_summary import nonnegative_integer
from rouge.engine.inventory_summary import unique_archives
from rouge.core.formatting import observation_time
from rouge.data_ref.run_settlement import MANUAL_LABEL, SETTLEMENT_MEASURES

MEASURES={'gold':'归档前最近读到的源石锭','parts_count':'归档前最近读到的零件数','relic_count':'归档前最近读到的藏品栏总数（含道具）',
          'valuation':'归档前最近读到的总估价'}


def numeric_value(state,key):
    if key=='relic_count':
        value=state.get('relic_count')
    else:
        resources=state.get('resources',{})
        if not isinstance(resources,dict):return None
        reading=resources.get(key,{})
        if not isinstance(reading,dict):return None
        if key == 'valuation' and observation_time(reading.get('captured_at')) == '读取时间未确认':
            return None
        value=reading.get('value')
    return value if nonnegative_integer(value)else None


def settlement_value(record, key, include_manual):
    value = record.get('settlement', {}).get(key)
    if not nonnegative_integer(value):
        return None, '未读到结算数据'
    if not include_manual:
        return None, '已有手动记录，当前未纳入'
    return value, MANUAL_LABEL


def sample_rows(records,key,relic_id=None,*,include_manual=False):
    if key not in(*MEASURES,*SETTLEMENT_MEASURES,'relic'):return []
    if key=='relic':
        from rouge.data_ref.catalog import catalog
        if relic_id not in catalog()['relics']:return []
    rows=[]
    for record in unique_archives(records):
        state=record['state']
        if key=='relic':
            included=complete_inventory(state);value=bool(active_record(state.get('relics',{}).get(relic_id,{'held':False}),'held'))if included else None
            reason='藏品清单已核对完整'if included else'清单尚未核对完整'
        elif key in SETTLEMENT_MEASURES:
            value, reason = settlement_value(record, key, include_manual)
            included = value is not None
        else:
            value=numeric_value(state,key);included=value is not None;reason='有可核对的已读数量'if included else'该数量未读到或无法核对'
            if key == 'valuation' and included:
                reason = '画面实读'
        rows.append({'id':state['id'],'state_sha256':record.get('state_sha256'),'started_at':state.get('started_at'),
            'included':included,'value':value,'reason':reason})
    return deepcopy(rows)


def sample_binding(row):
    if not isinstance(row,dict)or not isinstance(row.get('id'),str):return None
    digest=row.get('state_sha256')
    if not isinstance(digest,str)or len(digest)!=64 or any(c not in'0123456789abcdef'for c in digest):return None
    return {'id':row['id'],'state_sha256':digest}
