import json
import subprocess
import sys
from threading import Event

import httpx
import pytest

from rouge.cli import ReadOnlyTools
from rouge.platform.chat import ProviderConfig, stream_chat, text_tool_prompt, text_tool_round_trip


def cli(command, arguments=None, *options):
    result = subprocess.run(
        [sys.executable, '-m', 'rouge.cli', command, '--args', json.dumps(arguments or {}), *options],
        capture_output=True, check=False,
    )
    return result.returncode, json.loads(result.stdout)


@pytest.mark.parametrize(
    ('command', 'arguments', 'key'),
    [
        ('knowledge-search', {'query': '银灰'}, 'matches'),
        ('relic-pools', {'query': '热水壶', 'item_id': 'rogue_6_relic_legacy_1'}, 'pools'),
        ('event-choices', {'event_id': 'community_group_002', 'scene_key': 'community_group_002:scene:0'}, 'rows'),
        ('stage-mechanisms', {'stage_id': 'ro6_n_1_1'}, 'actions'),
        ('enemy-mechanisms', {'stage_id': 'ro6_n_1_1', 'enemy_id': 'enemy_2133_shdopl', 'level': 0}, 'records'),
        ('operator-dps', {'scenario': {'operator': 'silverash', 'skill': 3}}, 'report'),
    ],
)
def test_cli_public_queries(command, arguments, key):
    status, result = cli(command, arguments)
    assert status == 0, result
    assert result[key]
    if command == 'relic-pools':
        assert any(row['historical_frequencies'] for row in result['pools'])
        assert result['current_run_probability'] is None
    if command == 'operator-dps':
        assert result[key]['operator']['name'] == '凛御银灰'


def test_cli_environment_is_an_explicit_scenario():
    status, result = cli('enemy-environment', {
        'stage_id': 'ro6_n_1_1', 'enemy_id': 'enemy_2133_shdopl', 'level': 0, 'difficulty': 5, 'zone_id': 'zone_1',
    })
    assert status == 0, result
    assert result['reference_stats']['maxHp'] == 5000
    assert result['stats']['maxHp'] == 6565


def test_cli_current_run_projection_preserves_private_file(tmp_path):
    path = tmp_path / 'run.json'
    original = json.dumps({
        'id': 'internal-id', 'operators': {}, 'relics': {},
        'resources': {'parts_count': {'value': 3, 'captured_at': 100}},
    }).encode()
    path.write_bytes(original)
    status, result = cli('run-summary', None, '--run-state', str(path))
    assert status == 0, result
    assert result['parts_box'] == {'count_read': {'value': 3, 'captured_at': 100}, 'members': None, 'valuation': None}
    assert result['floor'] is None
    assert 'internal-id' not in json.dumps(result)
    assert path.read_bytes() == original


def test_cli_excludes_routes():
    status, result = cli('compare-routes')
    assert status == 2
    assert '只读' in result['error']


def fake_sse(monkeypatch, turns):
    requests = []

    def handle(request):
        requests.append((request.url.path, json.loads(request.content)))
        items = turns[len(requests) - 1]
        payload = ''.join(f'data: {json.dumps(item)}\n\n' if isinstance(item, dict) else f'data: {item}\n\n'
                          for item in items)
        return httpx.Response(200, text=payload)

    original_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **options: original_client(transport=httpx.MockTransport(handle), **options))
    return requests


def delta(**fields):
    return {'choices': [{'index': 0, 'delta': fields}]}


def completions_request(call_id, name, arguments):
    return delta(tool_calls=[{'index': 0, 'id': call_id, 'function': {'name': name, 'arguments': arguments}}])


def test_completions_multi_step_allowlist_and_tool_output(monkeypatch):
    requests = fake_sse(monkeypatch, [
        [completions_request('one', 'knowledge_search', '{"query":'),
         delta(tool_calls=[{'index': 0, 'function': {'arguments': '"银灰"}'}}]), '[DONE]'],
        [completions_request('two', 'run_summary', '{}'), '[DONE]'],
        [delta(content='查到了'), delta(content='凛御银灰'), '[DONE]'],
    ])
    tools = ReadOnlyTools({'resources': {'gold': {'value': 92187}}})
    seen = []
    history = [{'role': 'user', 'content': '查银灰'}]
    reply = ''.join(stream_chat(ProviderConfig('https://fixture.invalid/v1', 'fake'), history, '', Event(),
                                tools=tools.schemas(), dispatch=tools.dispatch, on_tool=seen.append))
    assert reply == '查到了凛御银灰'
    assert seen == ['knowledge_search']
    assert requests[0][0] == '/v1/chat/completions'
    messages = requests[-1][1]['messages']
    assert json.loads(messages[2]['content'])['matches'][0]['record_id'] == 'char_172_svrash'
    assert messages[2]['tool_call_id'] == 'one'
    assert 'error' in json.loads(messages[4]['content'])
    assert '92187' not in str(requests)
    assert len(history) == 1


def test_responses_transmits_output_items_and_matching_call_id(monkeypatch):
    function = {'id': 'fc_a', 'type': 'function_call', 'call_id': 'abc',
                'name': 'knowledge_search', 'arguments': '{"query":"银灰"}'}
    requests = fake_sse(monkeypatch, [
        [{'type': 'response.completed', 'response': {'output': [function]}}],
        [{'type': 'response.output_text.delta', 'delta': '银灰'},
         {'type': 'response.completed', 'response': {'output': []}}],
    ])
    tools = ReadOnlyTools()
    reply = ''.join(stream_chat(ProviderConfig('https://fixture.invalid/v1', 'fake', 'responses'),
                                [{'role': 'user', 'content': '查银灰'}], '', Event(),
                                tools=tools.schemas(), dispatch=tools.dispatch))
    assert reply == '银灰'
    assert requests[0][0] == '/v1/responses'
    followup = requests[1][1]['input']
    assert followup[1] == function
    assert followup[2]['call_id'] == 'abc'
    assert followup[2]['type'] == 'function_call_output'
    assert json.loads(followup[2]['output'])['matches']


def test_completions_tool_limit_stops_before_fourth_execution(monkeypatch):
    requests = fake_sse(monkeypatch, [
        [completions_request(str(index), 'knowledge_search', '{"query":"银灰"}'), '[DONE]']
        for index in range(5)
    ])
    tools = ReadOnlyTools()
    seen = []
    with pytest.raises(RuntimeError, match='上限'):
        list(stream_chat(ProviderConfig('https://fixture.invalid/v1', 'fake'), [], '', Event(),
                         tools=tools.schemas(), dispatch=tools.dispatch, on_tool=seen.append))
    assert len(requests) == 4
    assert len(seen) == 3


def test_desktop_protocol_only_executes_confirmed_whole_requests():
    tools = ReadOnlyTools()
    schemas = tools.schemas()
    location = {'floor': 2, 'difficulty': 3, 'node': None}
    prompt = text_tool_prompt('查银灰', schemas, location=location)
    assert '当前局事实' in prompt
    assert json.dumps(location, ensure_ascii=False) in prompt
    sent = []
    replies = iter(['<tool_call>{"name":"knowledge_search","arguments":{"query":"银灰"}}</tool_call>',
                    '<tool_call>{"name":"choose_route","arguments":{}}</tool_call>', '查到了银灰。'])

    def reply(text):
        sent.append(text)
        return next(replies)

    assert text_tool_round_trip(prompt, reply, tools=schemas, dispatch=tools.dispatch, cancellation=Event()) == '查到了银灰。'
    assert json.loads(sent[1].removeprefix('<tool_result>').removesuffix('</tool_result>'))['matches']
    assert '不提供路线推荐或代选' in sent[2]

    # No subsequent send is possible when delivery or confirmed reply is unresolved.
    uncertain_sends = []
    assert text_tool_round_trip(prompt, uncertain_sends.append, tools=schemas,
                                dispatch=tools.dispatch, cancellation=Event()) is None
    assert uncertain_sends == [prompt]
