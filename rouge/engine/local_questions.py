"""Resolve supported Chinese questions to the public, read-only tool registry."""

import re


_ROUTE_ADVICE = re.compile(r'(推荐|比较|排序|排名).{0,6}(路线|节点)|路线.{0,6}(推荐|排序|排名|比较)|选路|最优路线|哪条路最好')
_SKILL = re.compile(r'(?:[sS]|技能)\s*([123一二三])|([123一二三])技能')


def _named(question, rows):
    matches = [(title, identity) for title, identity in rows if title and title in question]
    # Aliases embedded in a full name do not make the full name ambiguous.
    matches = [(name, identity) for name, identity in matches
               if not any(name != other and name in other for other, _ in matches)]
    if len({name for name, _ in matches}) > 1:
        raise ValueError('请一次指定一个资料名称。')
    return [identity for _, identity in matches]


def intent(question, state):
    from rouge.data_ref.catalog import catalog, operator_profiles
    from rouge.data_ref import node_catalog

    compact = ''.join(question.split())
    if _ROUTE_ADVICE.search(compact):
        raise ValueError('可以查询节点、事件条件和历史频率。不提供路线推荐、比较或代选。')
    if re.search(r'本局.{0,6}(摘要|状态|读数|资源)|查看本局', compact):
        return 'run_summary', {}
    data = catalog()
    if re.search(r'藏品|收藏品|掉落|频率|池|哪里出|怎么获得|效果|是什么', compact):
        ids = _named(compact, ((row['name'], i) for i, row in data['relics'].items()))
        if len(ids) == 1:
            return 'relic_pools', {'query': '', 'item_id': ids[0]}
    if re.search(r'伤害|DPS|dps|技能', compact):
        ids = _named(compact, ((row['name'], i) for i, row in operator_profiles().items()))
        if ids:
            match = _SKILL.search(question)
            if not match or len(set(ids)) != 1:
                raise ValueError('请提供唯一的干员名称和技能编号，例如“凛御银灰三技能伤害”。')
            skill = int((match[1] or match[2]).translate(str.maketrans('一二三', '123')))
            return 'operator_dps', {'scenario': {'operator': ids[0], 'skill': skill}}
    events = node_catalog._data()['events']
    matches = _named(compact, ((event['title'], event) for event in events))
    if matches:
        if len(matches) != 1:
            raise ValueError('存在同名事件，请在事件资料页选择具体版本。')
        event, = matches
        scene = re.search(r'场景\s*(\d+)', question)
        index = int(scene[1]) - 1 if scene else 0
        if not 0 <= index < len(event['scenes']):
            raise ValueError('没有对应场景。')
        return 'event_choices', {'event_id': event['id'], 'scene_key': event['scenes'][index]['key']}
    stages = data['stages']
    ids = _named(compact, ((row['name'], i) for i, row in stages.items()))
    if ids:
        elite = '紧急' in compact
        if elite or '普通' in compact:
            ids = [i for i in ids if bool(stages[i]['isElite']) == elite]
        if len(ids) != 1:
            raise ValueError('请注明普通或紧急。仍有同名配置时，请在作战资料页选择具体版本。')
        stage_id, = ids
        from rouge.data_ref.current_battle_reference import stage_reference

        stage = stage_reference(stage_id)
        if stage is None:
            raise ValueError('当前关卡资料暂不可用。')
        enemies = stage['enemies']
        matches = _named(compact, ((row['name'], row) for row in enemies))
        if not matches:
            return 'stage_mechanisms', {'stage_id': stage_id}
        targets = {(row['id'], row['level']) for row in matches}
        if len(targets) != 1:
            raise ValueError('该敌人在本关有多个引用，请在作战页选择具体敌人。')
        enemy_id, level = targets.pop()
        arguments = dict(stage_id=stage_id, enemy_id=enemy_id, level=level)
        if re.search(r'属性|面板|生命|攻击|防御|法抗|数值|折算', compact):
            from rouge.data_ref.run_settings import config_data, difficulty_value

            config = state.get('config', {})
            difficulty = difficulty_value(config.get('difficulty'))
            zone = config.get('zone', {}).get('id')
            if difficulty is not None:
                arguments['difficulty'] = difficulty
            if zone in config_data()['zones']:
                arguments['zone_id'] = zone
            return 'enemy_environment', arguments
        return 'enemy_mechanisms', arguments
    query = re.sub(r'^(?:请|帮我|查|搜索|查询|一下)+', '', question).strip('？? ')
    return 'knowledge_search', {'query': query or question, 'limit': 5}


def answer(tool, result):
    if tool == 'run_summary':
        fields = {'floor': '楼层', 'difficulty': '保密等级', 'crew_count': '队伍人数', 'relic_count': '收藏品数量'}
        return result['status'] + '\n' + ' · '.join(
            f'{label} {result[key] if result[key] is not None else "—"}' for key, label in fields.items())
    if tool == 'knowledge_search':
        return '\n'.join(row['title'] for row in result['matches']) or '暂无匹配。可尝试输入完整资料名称。'
    if tool == 'relic_pools':
        lines = []
        for pool in result['pools'][:5]:
            lines.append(pool['name'])
            for row in pool['historical_frequencies'][:3]:
                rate = row['rate']
                frequency = '频率待确认' if rate is None else f"{rate:.1%}（{row['count']}/{row['total']}）"
                lines.append(f"  {row['label']} · {frequency}")
        return '藏品所属池（历史样本）\n' + '\n'.join(lines) if lines else '暂无已核验的藏品池记录。'
    if tool == 'event_choices':
        lines = [result['event']['title'] + ' · 公开选项']
        for row in result['rows'][:6]:
            lines.append(row['choice_title'] + (' · ' + row['conditional_text'] if row['conditional_text'] else ''))
            for entry in row['original_choice_records'][:1]:
                if entry.get('description'):
                    lines.append(re.sub(r'<[^>]*>', '', entry['description']))
        return '\n'.join(lines)
    if tool == 'stage_mechanisms':
        from rouge.data_ref.battle_data import battle_data

        stage = battle_data()['stages'][result['stage_id']]
        names = {row['id']: row['name'] for row in stage['enemies']}
        rows = [row for row in result['actions'] if row['type'] in ('SPAWN', 'ACTIVATE_PREDEFINED')]
        lines = [result['stage_name'] + ' · 固定配置（实际生成待确认）']
        for kind in ('SPAWN', 'ACTIVATE_PREDEFINED'):
            for row in [row for row in rows if row['type'] == kind and row['action'].get('key')][:4]:
                key = row['action']['key']
                target = names.get(key, key) if kind == 'SPAWN' else key
                lines.append(f"第 {row['wave']} 波 · {row['type_label']} · {target}")
        return '\n'.join(lines)
    if tool == 'enemy_environment':
        names = {'maxHp': '生命', 'atk': '攻击', 'def': '防御', 'magicResistance': '法抗'}
        return '已核验环境分项（仅关卡、难度与区域）\n' + ' · '.join(
            f'{label} {result["stats"][key]:g}' for key, label in names.items())
    if tool == 'enemy_mechanisms':
        from rouge.data_ref.battle_data import battle_data

        stage = battle_data()['stages'][result['stage_id']]
        enemy = next(row for row in stage['enemies']
                     if (row['id'], row['level']) == (result['enemy_id'], result['level']))
        if not enemy['abilities']:
            return f"{result['stage_name']} · {enemy['name']}\n机制暂无摘要，可展开本关查看原始配置。"
        abilities = '\n'.join(re.sub(r'<[^>]*>', '', item) for item in enemy['abilities'][:5])
        return f"{result['stage_name']} · {enemy['name']}机制\n{abilities}"
    report = result['report']
    chosen = {'timing', 'damage', 'healing', 'calculation_context'}
    return '\n'.join([f"{report['operator']['name']} · 技能 {report['skill_number']} · 估算"] + [
        f"{metric['label']} {metric['value']} {metric['unit']}"
        for section in report['sections'] if section['id'] in chosen
        for metric in section['metrics'] if metric['value'] is not None
    ][:12] + ['按默认培养和目标参数估算，可在计算页调整。'])
