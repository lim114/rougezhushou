"""Public, individually verified placements only. No seed generator."""
from rouge.data_ref.map_prediction import map_data

# (exact code, zone, template, node, row, column) -> (kind, published evidence)
VERIFIED = {}


def placements(code, graph):
    if not code or not graph or graph.get('status') != 'matched':
        return {}
    prefix = code, graph['zone_id'], graph['template_id']
    if not any(key[:3] == prefix for key in VERIFIED):
        return {}
    from collections import Counter
    counts = Counter(n['id'] for n in graph['nodes'])
    positions = {(n['id'], n['row'], n['col']) for t in map_data()['templates']
                 if (t['zone_id'], t['id']) == prefix[1:] for n in t['nodes']}
    found = {}
    for node in graph['nodes']:
        position = node['id'], node.get('row'), node.get('col')
        record = VERIFIED.get(prefix + position)
        if not record or not record[1].strip() or position not in positions or counts[node['id']] != 1:
            continue
        kind, source = record
        observed = node.get('observed_type') or ''
        candidates = (node.get('prediction') or {}).get('candidates') or ()
        if observed and not observed.startswith(('未知', '类型未确认')):
            continue
        if node.get('template_type') or node.get('remembered_type') or (candidates and kind not in candidates):
            continue
        found[node['id']] = kind, source
    return found
