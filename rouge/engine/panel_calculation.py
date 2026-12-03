
from rouge.engine.damage import _calculate_prepared
from rouge.engine.damage import _prepare_damage
from rouge.data_ref.catalog import catalog
from copy import deepcopy
import json
import math
from rouge.data_ref.catalog import operator_attributes
from hashlib import sha256

OPERATORS = ('kaltsit', 'silverash', 'mechanist')


LABELS = {'hp':'生命上限','attack':'攻击力','defense':'防御力',
          'resistance':'法术抗性','redeploy_seconds':'再部署秒数',
          'attack_speed':'攻速属性','block_count':'阻挡数',
          'deployment_cost':'部署费用','interval':'基础攻击间隔',
          'sp_recovery':'自然技力恢复速度'}


BOUNDARY = '局外声明条件下的计算对照；不证明当前客户端面板或原生时钟。'


class PanelObservationError(ValueError):
    """The caller's panel observation does not match its declared input contract."""


def _number(value, name, maximum=None):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
        raise ValueError(name+'需要有限非负数。')
    if maximum is not None and value>maximum:raise ValueError(name+'超出范围。')
    return value


def _integer(value, name, maximum):
    if not isinstance(value,int) or isinstance(value,bool) or not 0<=value<=maximum:
        raise ValueError(name+'需要规定范围内的整数。')
    return value


class CalibrationScenarioError(ValueError):
    """The submitted scenario cannot be normalized or encoded as calibration input."""


def _scenario(scenario, *, all_operators=False):
    if not isinstance(scenario,dict):raise CalibrationScenarioError('scenario需要JSON对象。')
    out=deepcopy(scenario)
    operator = out.get('operator')
    profiles = catalog()['operators']
    allowed = profiles if all_operators else OPERATORS
    if not isinstance(operator, str) or operator not in allowed:
        raise CalibrationScenarioError('此查询仅支持固定资料中已适配干员。' if all_operators else '校准工具仅支持首批三名干员。')
    if any(str(key).startswith('_') for key in out):raise CalibrationScenarioError('校准输入不能注入内部字段。')
    out.setdefault('skill',1);out.setdefault('skill_rank',10)
    elite = out.setdefault('elite',2)
    if 'level' not in out:
        phases = profiles[operator]['phases']
        out['level'] = phases[elite]['max_level'] if isinstance(elite, int) and not isinstance(elite, bool) and 0<=elite<len(phases) else None
    out.setdefault('trust',100);out.setdefault('potential',1)
    out.setdefault('module_id',None);out.setdefault('module_level',0)
    out.setdefault('timing_mode','frames')
    return out


def _source():return deepcopy(catalog()['source'])


def _cultivated(scenario, **overrides):
    s={**scenario,**overrides}
    return operator_attributes(s['operator'],s['elite'],s['level'],s['trust'],s['potential'],s['module_id'],s['module_level'])


def panel_layers(scenario):
    """Expose ordered cultivation/rune/talent/skill stages, without changing math."""
    panel, _ = _panel_calculation(scenario)
    return panel


def _panel_calculation(scenario):
    """Build the panel and retain its calculation for timing consumers."""
    return _normalized_panel_calculation(_scenario(scenario,all_operators=True))


def _normalized_panel_calculation(s):
    cult = _cultivated(s)
    prepared = _prepare_damage(deepcopy(s), cultivated_attributes=cult)
    result = _calculate_prepared(s, deepcopy(prepared))
    return _panel_snapshot(*_panel_context(s), cult, prepared, result), result


def _panel_context(s):
    ctx = {'scenario': deepcopy(s), 'source_commit': catalog()['source']['commit']}
    try:
        encoded = json.dumps(ctx, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    except (ValueError, TypeError) as error:
        raise CalibrationScenarioError(str(error)) from error
    return ctx, sha256(encoded).hexdigest()


def _panel_snapshot(ctx, token, cult, prepared, result):
    s = ctx['scenario']
    resolved, rune, _, _ = prepared
    base = result['estimate']['base_stats']
    skill=result['estimate']['skill']
    stages=[('培养与模组',cult),('藏品与分队符文写回',rune),('已覆盖常态天赋与效果',base),
            ('技能期间参考',{'attack':skill.get('skill_attack'),
              'attack_speed':skill.get('skill_attack_speed_reference')})]
    rows=[]
    for field,label in LABELS.items():
        values = []
        previous = None
        for name, stats in stages:
            value = stats.get(field)
            delta = value - previous if value is not None and previous is not None else None
            values.append({'stage': name, 'value': value, 'delta_from_previous': delta})
            previous = value
        if any(v['value'] is not None for v in values):rows.append({'field':field,'label':label,'stages':values})
    profile=catalog()['operators'][s['operator']]
    panel={'operator':profile['name'],'operator_key':s['operator'],'operator_id':profile['id'],
            'selected_operator':{'key':s['operator'],'id':profile['id'],'name':profile['name']},'context':ctx,
            'context_token':token,'rows':rows,'panels':{name:deepcopy(stats) for name,stats in stages},
            'rune_sources':deepcopy(resolved.get('_attribute_runes',[])),
            'native_panel_reference':deepcopy(result['panel_native_finalization']),
            'source':_source(),'model_complete':result['estimate'].get('complete',False),
            'warnings':deepcopy(result.get('warnings',[])),'native_verified':False,
            'notes':[BOUNDARY,'相邻层差值用于定位偏差，不代表把跨层效果相加即可重新得到结果。',
                     '技能面板仅列当前模型已输出的攻击与攻速；未覆盖的技能生命、防御变化没有伪造数值。']}
    return panel
