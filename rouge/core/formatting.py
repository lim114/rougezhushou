import math
from datetime import datetime


def number(value):
    return format(value, 'g') if type(value) in (int, float) and math.isfinite(value) else '未知'


def metric(key,label,value,unit=''):
    return {'key':key,'label':label,'value':value,'unit':unit}


def section(key,title,metrics=(),notes=()):
    return {'id':key,'title':title,'metrics':list(metrics),'notes':list(notes)}


def value_text(value):
    if value is None:return '未知'
    if isinstance(value,bool):return '是（明确字段）' if value else '否（明确字段）'
    if isinstance(value,(int,float)) and math.isfinite(value):return f'{value:g}'
    return str(value)


def observation_time(value):
    if type(value) not in (int, float):
        return '读取时间未确认'
    try:
        if not math.isfinite(value):
            return '读取时间未确认'
        return datetime.fromtimestamp(value).strftime('%Y-%m-%d %H:%M:%S')
    except (OSError, ValueError, OverflowError):
        return '读取时间未确认'
