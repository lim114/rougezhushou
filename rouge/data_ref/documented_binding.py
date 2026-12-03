import json
from copy import deepcopy
from rouge.core.json_eq import same
from rouge.data_ref import node_catalog

_DOCUMENTED_GROUPS = {
    'community_group_019': ('current_peace', 'peace343', '和平守卫者'),
    'community_group_023': ('current_resting', 'resting345', '安眠一隅'),
}


def documented_binding(record, packet, digest):
    group_id = record['id']
    _, reader, title = _DOCUMENTED_GROUPS[group_id]
    if packet is None:
        return None
    data = packet['data']
    binding = data['catalogue_binding']
    if any(key not in record or not same(record[key], value)
           for key, value in binding['expected_summary'].items()):
        return None
    legacy = binding['expected_legacy_event']
    if 'scenes' in record and not same(record['scenes'], legacy['scenes']):
        return None
    if not same(node_catalog._event(group_id), legacy):
        return None
    identity = json.loads(json.dumps(packet['source_identity']))
    return {**deepcopy(binding), 'legacy_event_id': group_id, 'title': title, 'reader': reader,
            'current_event': deepcopy(data['event']), 'current_original_scenes': deepcopy(data['originals']['scenes']),
            'current_source_identity': identity, 'source_identity': (digest, deepcopy(identity)),
            'reference_only': True, 'actual_node_version_confirmed': False,
            'actual_scene': None, 'actual_choice': None, 'run_updated': False}
