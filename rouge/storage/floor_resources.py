
from copy import deepcopy
from rouge.data_ref.resource_history import numeric_read
from rouge.core.formatting import observation_time
from rouge.data_ref.resource_history import read_capacity
from rouge.data_ref.resource_history import resource_name

def record_snapshot(state,observed,at,*,history_start=None):
    from rouge.data_ref.run_settings import config_data
    zone=(observed.get('config')or{}).get('zone')or{};graph=observed.get('map')or{};zid=None;template=None
    saved=state.get('maps',{}).get(graph.get('zone_id'))or{}
    if graph.get('status')=='matched'and saved.get('captured_at')==at and saved.get('template_id')==graph.get('template_id'):
        zid=graph.get('zone_id');template=graph.get('template_id')
    elif not zone.get('reused_from_run')and(state.get('config',{}).get('zone')or{}).get('captured_at')==at:zid=zone.get('id')
    if zid not in config_data()['zones']:return False
    from rouge.data_ref.relic_counter_semantics import RESOURCE_CAPACITY_LABELS
    values={};capacities={}
    raw=observed.get('resources');raw=raw if isinstance(raw,dict)else{}
    accepted_resources=state.get('resources',{})
    for key,record in raw.items():
        accepted=accepted_resources.get(key)or{}
        if isinstance(record,dict)and numeric_read(record.get('value'))and accepted.get('value')==record['value']and accepted.get('captured_at')==at:
            values[key]=record['value']
            capacity=read_capacity(record.get('capacity'),record['value'])
            if key in RESOURCE_CAPACITY_LABELS and capacity is not None and accepted.get('capacity')==capacity:capacities[key]=capacity
    if not values:return False
    prior=next((r for r in reversed(state.get('history',[]))if r.get('kind')=='floor_resources_read'),None)
    identity={'zone_id':zid,'template_id':template,'values':values}
    if capacities or (prior and 'capacities'in prior):identity['capacities']=capacities
    if prior and all(prior.get(k)==v for k,v in identity.items()):return False
    history=state['history'];index=len(history)
    if history_start is not None:
        # Same observation, not an earlier read: keep layout ownership before
        # the snapshot and let this batch's map rows see its accepted resources.
        index=next((i for i in range(history_start,len(history))if history[i].get('zone_id')==zid
                    and history[i].get('kind')in('map_position_updated','map_node_revealed','map_node_passed','map_node_content_confirmed')),index)
    history.insert(index,{'kind':'floor_resources_read','at':at,**identity,'source':'same_frame_zone_and_resources'});return True


def snapshots(state):
    from rouge.data_ref.run_settings import config_data
    from rouge.data_ref.relic_counter_semantics import RESOURCE_CAPACITY_LABELS
    result=[]
    for index,event in enumerate(state.get('history',[])):
        if not isinstance(event,dict)or event.get('kind')!='floor_resources_read'or event.get('source')!='same_frame_zone_and_resources':continue
        zone_id=event.get('zone_id');raw_values=event.get('values')
        if not isinstance(zone_id,str)or zone_id not in config_data()['zones']or not isinstance(raw_values,dict):continue
        values={k:v for k,v in raw_values.items()if isinstance(k,str)and numeric_read(v)}
        if values:
            row={**deepcopy(event),'values':values,'index':index}
            if 'capacities'in event:
                raw=event['capacities']
                if not isinstance(raw,dict):raw={}
                row['capacities']={k:c for k,v in values.items()if k in RESOURCE_CAPACITY_LABELS and (c:=read_capacity(raw.get(k),v))is not None}
            result.append(row)
    return result


def snapshot_entries(row):
    capacities=row.get('capacities',{})
    return [{'key':key,'name':resource_name(key),'value':f'{value:g}'+('/'+str(capacities[key])if key in capacities else'')}
        for key,value in row['values'].items()]


def snapshot_text(row):
    if row is None:return '该层当时资源尚未记录；不使用当前资源补写。'
    return '该区域读取时（'+observation_time(row.get('at'))+'）：'+'　'.join(r['name']+' '+r['value']for r in snapshot_entries(row))+'。未列字段未读；不是入层、出层或结算。'
