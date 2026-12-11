"""Provider-neutral streamed chat. No credentials are logged or persisted here."""
import json
import re
from dataclasses import dataclass
from urllib.parse import urlsplit
import httpx

@dataclass(frozen=True)
class ProviderConfig:
    base_url: str
    model: str
    protocol: str = 'chat_completions'
    timeout: float = 60

MAX_TOOL_CALLS = 3


def _tool_output(name, arguments, allowed, dispatch, on_tool):
    if name not in allowed:
        return json.dumps({'error': '仅支持已公布的只读工具；不提供路线推荐或代选。'}, ensure_ascii=False)
    try:
        payload = json.loads(arguments)
        if not isinstance(payload, dict):
            raise ValueError('工具参数需要 JSON 对象。')
        if on_tool:
            on_tool(name)
        result = dispatch(name, payload)
    except (ValueError, KeyError) as error:
        result = {'error': str(error)}
    return json.dumps(result, ensure_ascii=False, allow_nan=False)


def _stream_turn(response, protocol, cancellation, calls, output):
    for line in response.iter_lines():
        if cancellation.is_set():
            return
        if not line.startswith('data:'):
            continue
        data = line[5:].strip()
        if data == '[DONE]':
            return
        event = json.loads(data)
        if 'error' in event:
            raise RuntimeError('服务返回生成错误。')
        if protocol == 'responses':
            kind = event.get('type')
            if kind == 'response.completed':
                output.extend(event.get('response', {}).get('output', []))
                return
            if kind in ('response.failed', 'response.incomplete', 'error'):
                raise RuntimeError('服务生成失败或未完成。')
            if kind == 'response.output_text.delta':
                yield event['delta']
            continue
        for choice in event.get('choices', []):
            if choice.get('index', 0) != 0:
                continue
            delta = choice.get('delta', {})
            if delta.get('content'):
                yield delta['content']
            for part in delta.get('tool_calls', []):
                call = calls.setdefault(part['index'], {'id': '', 'type': 'function',
                                                       'function': {'name': '', 'arguments': ''}})
                if part.get('id'):
                    call['id'] = part['id']
                for key in ('name', 'arguments'):
                    call['function'][key] += part.get('function', {}).get(key) or ''
    if not cancellation.is_set():
        raise ConnectionError('回答流在完成标记之前中断；保留的内容是未完成回答。')


def validate_provider(config):
    url = urlsplit(config.base_url)
    if url.username or url.password or url.query or url.fragment:
        raise ValueError('服务地址不能包含凭据、查询参数或片段。')
    if url.scheme != 'https' and not (url.scheme == 'http' and url.hostname in ('localhost','127.0.0.1','::1')):
        raise ValueError('服务地址需要 HTTPS，本机测试地址可使用 HTTP。')
    if not config.model.strip():
        raise ValueError('请填写服务商提供的模型标识。')
    if config.protocol not in ('chat_completions', 'responses'):
        raise ValueError('协议尚未实现。')
    if not url.hostname:
        raise ValueError('请填写服务地址的主机名。')


def stream_chat(config, messages, api_key, cancellation, *, tools=None, dispatch=None, on_tool=None):
    validate_provider(config)
    if cancellation.is_set():
        return
    headers = {'Accept': 'text/event-stream'}
    if api_key:
        headers['Authorization'] = f'Bearer {api_key}'
    completions = config.protocol == 'chat_completions'
    input_key = 'messages' if completions else 'input'
    history = list(messages)
    body = {'model': config.model, input_key: history, 'stream': True}
    endpoint = '/chat/completions' if completions else '/responses'
    allowed = {tool['name'] for tool in tools or ()}
    if tools:
        if dispatch is None:
            raise ValueError('已配置工具但缺少只读分发器。')
        body['tools'] = [{'type': 'function', 'function': tool} if completions
                         else {'type': 'function', 'strict': False, **tool} for tool in tools]
    remaining = MAX_TOOL_CALLS
    try:
        with httpx.Client(timeout=config.timeout, trust_env=False, follow_redirects=False) as client:
            while not cancellation.is_set():
                fragments, output, text = {}, [], []
                with client.stream('POST', config.base_url.rstrip('/') + endpoint, json=body, headers=headers) as response:
                    if response.status_code != 200:
                        raise RuntimeError(f'服务返回 HTTP {response.status_code}，请核对地址、模型及凭据。')
                    for chunk in _stream_turn(response, config.protocol, cancellation, fragments, output):
                        text.append(chunk)
                        yield chunk
                if cancellation.is_set():
                    return
                if completions:
                    calls = [call for _, call in sorted(fragments.items())]
                    requested = [(call['id'], call['function']['name'], call['function']['arguments']) for call in calls]
                else:
                    requested = [(item['call_id'], item['name'], item['arguments'])
                                 for item in output if item.get('type') == 'function_call']
                if not requested:
                    return
                if len(requested) > remaining:
                    raise RuntimeError('本次回答已达到只读工具调用上限。')
                if not allowed:
                    raise RuntimeError('服务请求了未启用的工具。')
                ids = [call_id for call_id, _, _ in requested]
                if not all(ids) or len(set(ids)) != len(ids):
                    raise RuntimeError('工具调用缺少可唯一匹配的标识。')
                remaining -= len(requested)
                if completions:
                    history.append({'role': 'assistant', 'content': ''.join(text) or None, 'tool_calls': calls})
                else:
                    history.extend(output)
                for call_id, name, arguments in requested:
                    if cancellation.is_set():
                        return
                    result = _tool_output(name, arguments, allowed, dispatch, on_tool)
                    history.append({'role': 'tool', 'tool_call_id': call_id, 'content': result} if completions else
                                   {'type': 'function_call_output', 'call_id': call_id, 'output': result})
    except httpx.TimeoutException:
        raise TimeoutError('服务响应超时。') from None
    except httpx.HTTPError:
        raise ConnectionError('网络连接失败；请检查服务地址及网络。') from None


def text_tool_prompt(question, tools, *, location=None):
    """Prepare a prompt for a caller-authorized text transport or a test fixture."""
    protocol = (
        '可使用下列只读工具。每次需要工具时，整条回复只写 '
        '<tool_call>{"name":"工具名","arguments":{}}</tool_call>。'
        '收到 <tool_result> 后可继续查询，或直接用中文回答。'
        '区分公开历史频率、规则与当前局事实。未确认的信息保持未知。'
        '不提供路线推荐、排名、比较或自动选路。'
    )
    context = '' if location is None else '\n本局位置摘要：' + json.dumps(location, ensure_ascii=False)
    return protocol + '\n工具：' + json.dumps(tools, ensure_ascii=False) + context + '\n问题：' + question


def text_tool_round_trip(prompt, exchange, *, tools, dispatch, cancellation, on_tool=None):
    """Use confirmed full replies from an injected transport.

    exchange(text) returns a confirmed reply or None when delivery/reply is
    unresolved. The caller owns delivery/readback and this loop never replays.
    """
    allowed = {tool['name'] for tool in tools}
    for step in range(MAX_TOOL_CALLS + 1):
        if cancellation.is_set():
            return None
        reply = exchange(prompt)
        if reply is None or cancellation.is_set():
            return None
        match = re.fullmatch(r'\s*<tool_call>(.*?)</tool_call>\s*', reply, re.DOTALL)
        if match is None:
            return reply
        if step == MAX_TOOL_CALLS:
            raise RuntimeError('本次回答已达到只读工具调用上限。')
        try:
            call = json.loads(match[1])
            if not isinstance(call, dict) or set(call) != {'name', 'arguments'} or not isinstance(call['name'], str):
                raise ValueError('工具请求需要名称和参数。')
            result = _tool_output(call['name'], json.dumps(call['arguments']), allowed, dispatch, on_tool)
        except ValueError as error:
            result = json.dumps({'error': str(error)}, ensure_ascii=False)
        prompt = '<tool_result>' + result.replace('<', '\\u003c') + '</tool_result>'
