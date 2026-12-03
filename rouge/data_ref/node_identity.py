
import json

def content_identity(content):
    if not content:return None
    return json.dumps({k:content.get(k) for k in ('kind','title','node_type','node_type_candidates',
        'variant_id','variants','scene_candidates','visible_options','identity_status')},sort_keys=True,ensure_ascii=False)
