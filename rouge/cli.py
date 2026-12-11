"""Headless, read-only game references and calculations."""

import argparse
import json
import sys
from pathlib import Path

from rouge.core.constants import NORMAL_GRADES
from rouge.core.resources import PROJECT
from rouge.data_ref.record_flags import active_record, record_flag
from rouge.data_ref.run_settings import config_data, difficulty_value


def summarize_run(state):
    config = state.get('config', {})
    zone = config.get('zone', {})
    zone_id = zone.get('id')
    graph = state.get('maps', {}).get(zone_id, {})
    resources = {
        key: {field: record[field] for field in ('value', 'capacity', 'captured_at') if field in record}
        for key, record in state.get('resources', {}).items()
    }
    return {
        'status': '本局保留读数，当前画面待确认',
        'last_read': state.get('last_read'),
        'floor': zone.get('main_zone_index'),
        'zone': zone.get('name'),
        'last_confirmed_node': graph.get('last_confirmed_current_node'),
        'node_confirmed_at': graph.get('current_node_confirmed_at'),
        'difficulty': difficulty_value(config.get('difficulty')),
        'resources': resources,
        'relic_count': state.get('relic_count'),
        'relics': sorted(key for key, row in state.get('relics', {}).items() if active_record(row, 'held')),
        'tools': sorted(key for key, row in state.get('tactical_tools', {}).items() if active_record(row, 'held')),
        'crew_count': state.get('crew_count'),
        'operators': sorted(key for key, row in state.get('operators', {}).items() if record_flag(row, 'present') is True),
        'parts_box': {'count_read': resources.get('parts_count'), 'members': None, 'valuation': None},
    }


def knowledge_search(query, limit=12):
    from rouge.data_ref.knowledge_store import store

    matches = store().search(query, limit)
    return {'status': '已查询公开知识库' if matches else '暂无资料', 'matches': matches or []}


def relic_pools(query, version=None, item_id=None):
    from rouge.data_ref.public_archive import distributions, load, member_frequency, pool_rows

    data = load()
    version = version or data['default_version']
    if version not in data['versions']:
        raise ToolInputError('该版本暂无资料。')
    pools = pool_rows(data, version, query)
    if item_id is not None:
        pools = [pool for pool in pools if item_id in pool['collectibles']]
    rows = []
    for pool in pools:
        row = {key: pool[key] for key in ('id', 'name', 'collectibles', 'description', 'sourceReferences') if key in pool}
        row['historical_frequencies'] = [
            {'source': key, 'label': label, **member_frequency(pool, distribution, item_id)}
            for key, label, distribution in distributions(pool)
        ] if item_id is not None else []
        rows.append(row)
    return {'status': '公开资料' if rows else '暂无资料', 'version': version,
            'version_applicability': data['version_applicability'], 'provenance': data['provenance'],
            'item_id': item_id, 'pools': rows, 'current_run_probability': None}


def event_choices(event_id, scene_key, context=None):
    from rouge.data_ref.event_planning import choice_eligibility

    return choice_eligibility(event_id, scene_key, context)


def stage_mechanisms(stage_id):
    from rouge.engine.battle_planning import action_catalog

    return action_catalog(stage_id)


def enemy_mechanisms(stage_id, enemy_id, level):
    from rouge.engine.battle_planning import mechanism_provenance

    return mechanism_provenance(stage_id, enemy_id, level)


def enemy_environment(stage_id, enemy_id, level, difficulty=None, zone_id=None):
    from rouge.engine.enemy_environment import resolve_enemy

    if difficulty is not None and difficulty not in NORMAL_GRADES:
        raise ToolInputError('保密等级超出常规模式范围。')
    zone = None
    if zone_id is not None:
        zone = config_data()['zones'].get(zone_id)
        if zone is None:
            raise ToolInputError('区域暂无资料。')
        zone = {'id': zone_id, **zone}
    scenario = {'target_enemy': {'stage_id': stage_id, 'enemy_id': enemy_id, 'level': level},
                'run_config': {'zone': zone}}
    resolution = {'difficulty': None if difficulty is None else {'value': difficulty},
                  'notes': [], 'pending': []}
    resolve_enemy(scenario, resolution, panel_only=True)
    return resolution['enemy']


def operator_dps(scenario):
    from rouge.engine.damage import calculate_damage

    if not isinstance(scenario.get('operator'), str) or type(scenario.get('skill')) is not int:
        raise ToolInputError('计算需要干员ID和整数技能编号。')
    # The engine builds the report from the qualified scenario and calculation.
    return calculate_damage(scenario)


class ToolInputError(ValueError):
    """An unknown tool or an invalid invocation."""


TOOLS = {
    'knowledge_search': (knowledge_search, '检索公开知识库标题与记录ID。', {'query': 'string', 'limit': 'integer'}, ('query',)),
    'relic_pools': (relic_pools, '查公开藏品池。提供 item_id 以取得分来源历史样本频率。', {'query': 'string', 'version': 'string', 'item_id': 'string'}, ('query',)),
    'event_choices': (event_choices, '查事件场景选项和前置条件。', {'event_id': 'string', 'scene_key': 'string', 'context': 'object'}, ('event_id', 'scene_key')),
    'stage_mechanisms': (stage_mechanisms, '查固定关卡脚本和机制。', {'stage_id': 'string'}, ('stage_id',)),
    'enemy_mechanisms': (enemy_mechanisms, '查固定关卡指定引用等级的敌人机制。', {'stage_id': 'string', 'enemy_id': 'string', 'level': 'integer'}, ('stage_id', 'enemy_id', 'level')),
    'enemy_environment': (enemy_environment, '局外折算固定敌人属性。难度和区域可留空。', {'stage_id': 'string', 'enemy_id': 'string', 'level': 'integer', 'difficulty': 'integer', 'zone_id': 'string'}, ('stage_id', 'enemy_id', 'level')),
    'operator_dps': (operator_dps, '用已声明场景计算干员DPS，包括伤害估算与报告。scenario 需要 operator 和 skill。', {'scenario': 'object'}, ('scenario',)),
}
_JSON_TYPES = {'string': str, 'integer': int, 'object': dict}


class ReadOnlyTools:
    """Share the same callable allowlist across CLI and chat adapters."""

    def __init__(self, run_snapshot=None):
        self.run_snapshot = run_snapshot

    def _available(self, include_run):
        tools = dict(TOOLS)
        if include_run and self.run_snapshot is not None:
            tools['run_summary'] = (self._run_summary, '显示已确认的本局保留读数。', {}, ())
        return tools

    def _run_summary(self):
        return summarize_run(self.run_snapshot)

    def answer_local(self, question):
        from rouge.engine.local_questions import answer, intent

        name, arguments = intent(question, self.run_snapshot or {})
        result = self.dispatch(name, arguments)
        return name, arguments, result, answer(name, result)

    def schemas(self, include_run=False):
        return [
            {'name': name, 'description': description,
             'parameters': {'type': 'object', 'properties': {field: {'type': kind} for field, kind in fields.items()},
                            'required': list(required), 'additionalProperties': False}}
            for name, (_, description, fields, required) in self._available(include_run).items()
        ]

    def dispatch(self, name, arguments):
        tools = self._available(True)
        if not isinstance(name, str) or name not in tools:
            raise ToolInputError('仅支持已公布的只读工具，不提供路线推荐、排名、比较或自动选路。')
        operation, _, fields, required = tools[name]
        if (not isinstance(arguments, dict) or set(arguments) - fields.keys()
                or not set(required) <= arguments.keys()
                or any(type(value) is not _JSON_TYPES[fields[key]] for key, value in arguments.items())):
            raise ToolInputError('工具参数缺失、类型错误或含未声明字段。')
        if name == 'knowledge_search' and not 1 <= arguments.get('limit', 12) <= 40:
            raise ToolInputError('查找条数应为 1–40。')
        return operation(**arguments)


def main():
    parser = argparse.ArgumentParser(description='黑流树海本地只读查询与局外计算')
    parser.add_argument('command', help='、'.join([*(name.replace('_', '-') for name in TOOLS), 'run-summary']))
    parser.add_argument('--args', default='{}', help='工具参数 JSON 对象')
    parser.add_argument('--run-state', type=Path, default=PROJECT / '.local/run-state.json',
                        help='本局记录文件，仅供 run-summary 读取')
    args = parser.parse_args()
    command = args.command.replace('-', '_')
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        state = None
        if command == 'run_summary':
            try:
                state = json.loads(args.run_state.read_text(encoding='utf-8-sig'))
            except FileNotFoundError:
                print(json.dumps({'status': '暂无本局记录'}, ensure_ascii=False))
                return 0
            from rouge.storage.run_state import _validate_saved_containers

            _validate_saved_containers(state)
        result = ReadOnlyTools(state).dispatch(command, json.loads(args.args))
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    except (ValueError, KeyError, OSError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False))
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
