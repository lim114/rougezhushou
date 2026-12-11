from copy import deepcopy

import pytest

from rouge.cli import ReadOnlyTools
from rouge.data_ref import node_catalog


@pytest.mark.parametrize("question,tool,text", [
    ("查银灰", "knowledge_search", "银灰"),
    ("热水壶在哪个藏品池", "relic_pools", "3.1%"),
    ("普通猎犬病原有哪些装置", "stage_mechanisms", "激活预置实体"),
    ("普通猎犬病原 空值体属性", "enemy_environment", "生命"),
    ("普通猎犬病原 空值体机制", "enemy_mechanisms", "机制"),
    ("凛御银灰三技能伤害", "operator_dps", "DPS"),
    ("本局当前状态", "run_summary", "队伍人数 5"),
])
def test_offline_chinese_questions(question, tool, text):
    state = {"crew_count": 5}
    original = deepcopy(state)
    name, arguments, result, rendered = ReadOnlyTools(state).answer_local(question)
    assert name == tool, arguments
    assert result and text in rendered
    assert state == original


def test_event_returns_read_only_choices():
    event = next(row for row in node_catalog._data()['events'] if row['id'] == 'community_group_002')
    name, _, result, rendered = ReadOnlyTools({}).answer_local(f"事件{event['title']}选项")
    assert name == 'event_choices'
    assert result['rows'] and '想要一个能节省力气的' in rendered


def test_route_recommendation_stays_outside_local_registry():
    with pytest.raises(ValueError, match='不提供路线推荐'):
        ReadOnlyTools({}).answer_local('推荐一下接下来的路线')
