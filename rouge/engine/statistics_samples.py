
from rouge.data_ref.record_flags import active_record
from rouge.engine.inventory_summary import complete_inventory
from copy import deepcopy
from rouge.engine.inventory_summary import nonnegative_integer
from rouge.engine.inventory_summary import unique_archives

MEASURES={'gold':'归档前最近读到的源石锭','parts_count':'归档前最近读到的零件数','relic_count':'归档前最近读到的藏品栏总数（含道具）'}


def numeric_value(state,key):
    if key=='relic_count':
        value=state.get('relic_count')
    else:
        resources=state.get('resources',{})
        if not isinstance(resources,dict):return None
        reading=resources.get(key,{})
        if not isinstance(reading,dict):return None
        value=reading.get('value')
    return value if nonnegative_integer(value)else None


def sample_rows(records,key,relic_id=None):
    if key not in(*MEASURES,'relic'):return []
    if key=='relic':
        from rouge.data_ref.catalog import catalog
        if relic_id not in catalog()['relics']:return []
    rows=[]
    for record in unique_archives(records):
        state=record['state']
        if key=='relic':
            included=complete_inventory(state);value=bool(active_record(state.get('relics',{}).get(relic_id,{'held':False}),'held'))if included else None
            reason='藏品清单已核对完整'if included else'清单尚未核对完整'
        else:
            value=numeric_value(state,key);included=value is not None;reason='有可核对的已读数量'if included else'该数量未读到或无法核对'
        rows.append({'id':state['id'],'state_sha256':record.get('state_sha256'),'started_at':state.get('started_at'),
            'included':included,'value':value,'reason':reason})
    return deepcopy(rows)


def sample_binding(row):
    if not isinstance(row,dict)or not isinstance(row.get('id'),str):return None
    digest=row.get('state_sha256')
    if not isinstance(digest,str)or len(digest)!=64 or any(c not in'0123456789abcdef'for c in digest):return None
    return {'id':row['id'],'state_sha256':digest}
