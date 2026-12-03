
from rouge.core.resources import DATA as PACKAGE_DATA_DIR
from pathlib import Path
import copy
import json
from functools import lru_cache

DATA=PACKAGE_DATA_DIR


@lru_cache(maxsize=1)
def battle_data():
    return json.loads((DATA/'battle-previews.json').read_text(encoding='utf-8'))


def display_cell(position,rows,cols):
    if not isinstance(position,dict):return None
    r=position.get('row');c=position.get('col')
    if any(isinstance(x,bool) or not isinstance(x,int) for x in (r,c)):return None
    if not (0<=r<rows and 0<=c<cols):return None
    return {'row':rows-1-r,'col':c}


def route_reference(stage,index):
    routes=stage['routes'];rows=len(stage['map']);cols=len(stage['map'][0])
    if isinstance(index,bool) or not isinstance(index,int) or not 0<=index<len(routes):
        return {'start':None,'end':None,'points':[],'checkpoints':[],'pending':['基础路线引用缺失或越界。']}
    route=routes[index];motion=route.get('motionMode')
    if motion not in ('WALK','FLY'):
        return {'start':None,'end':None,'points':[],'checkpoints':[],
            'pending':['路线移动类型未定义，不能将序列化占位坐标当出生格。']}
    start=display_cell(route.get('startPosition'),rows,cols)
    end=display_cell(route.get('endPosition'),rows,cols)
    points=[];checkpoints=[];pending=[]
    continuous=True
    if start:points.append({'kind':'start',**start})
    for cp in route.get('checkpoints') or []:
        # WAIT positions can be serialized placeholders; only spatial types map.
        kind=cp['type']
        if kind in ('DISAPPEAR','APPEAR_AT_POS'):continuous=False
        cell=display_cell(cp.get('position'),rows,cols) if kind in ('MOVE','APPEAR_AT_POS') else None
        checkpoints.append({'type':kind,'time':cp.get('time'),'cell':cell})
        if cell:points.append({'kind':kind,**cell})
    if end:points.append({'kind':'end',**end})
    if not start or not end:pending.append('路线存在地图外端点；不裁剪为地图内出生格。')
    offset=route.get('spawnOffset') or {};random_range=route.get('spawnRandomRange') or {}
    if any(v for d in (offset,random_range) for v in d.values()):pending.append('存在出生偏移/随机范围，图上标记仅为名义格。')
    if not continuous:
        pending.append('包含消失/再出现检查点；不连接为连续寻路轨迹。')
    return {'start':start,'end':end,'points':points,'checkpoints':checkpoints,
        'motion':motion,'offset':copy.deepcopy(offset),
        'random_range':copy.deepcopy(random_range),'pending':pending,
        'path_is_actual':False,'continuous_reference':continuous}
