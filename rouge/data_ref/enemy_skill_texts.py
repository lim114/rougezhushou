
import json
import math

def raw_text(value):
    if value is None:return '未知'
    if isinstance(value,bool):return 'true' if value else 'false'
    if isinstance(value,(int,float)):
        return f'{value:g}' if math.isfinite(value) else '未知'
    if isinstance(value,(list,dict)):return json.dumps(value,ensure_ascii=False,separators=(',',':'))
    return str(value)


def blackboard_text(values):
    if values is None:return '未列出'
    if not isinstance(values,list):return '格式未确认：'+raw_text(values)
    if not values:return '当前字段为空（不证明没有其他脚本参数）'
    parts=[]
    for v in values:
        if not isinstance(v,dict):parts.append('格式未确认：'+raw_text(v));continue
        value=v.get('valueStr') if v.get('valueStr') is not None else v.get('value')
        parts.append(str(v.get('key') or '未命名参数')+' = '+raw_text(value))
    return '；'.join(parts)


def definition_text(d):
    lines=[];skills=d.get('skills');sp=d.get('spData');talents=d.get('talentBlackboard')
    if skills is not None:
        if not isinstance(skills,list):lines.append('技能列表格式未确认：'+raw_text(skills))
        elif not skills:lines.append('技能字段为空（不证明没有默认/隐藏技能）。')
        else:
            for i,s in enumerate(skills,1):
                if not isinstance(s,dict):lines.append('技能条目格式未确认：'+raw_text(s));continue
                lines.append(f"招式配置 {i} · 标识：{raw_text(s.get('prefabKey'))}")
                lines.append('冷却参数：'+raw_text(s.get('cooldown'))+'；初始冷却参数：'+raw_text(s.get('initCooldown'))+
                    '；技力需求：'+raw_text(s.get('spCost'))+'；优先级参数：'+raw_text(s.get('priority')))
                lines.append('招式参数：'+blackboard_text(s.get('blackboard')))
    if sp is not None:
        if isinstance(sp,dict):
            lines.append('技力配置：'+'；'.join(label+' = '+raw_text(sp.get(key)) for key,label in (
                ('spType','回复类型'),('maxSp','上限'),('initSp','初始技力'),('increment','回复增量'))))
        else:lines.append('技力配置格式未确认：'+raw_text(sp))
    if talents is not None and (talents or not isinstance(talents,list)):
        lines.append('机制参数：'+blackboard_text(talents))
    return lines
