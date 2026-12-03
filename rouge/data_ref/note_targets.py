
import json
from rouge.data_ref import expansion_reference as model

KINDS={'stages':'reference-stage','scenes':'reference-scene'}


def note_for(category,identity):
    if not isinstance(category,str)or category not in KINDS or not isinstance(identity,str)or not identity:return None
    result=model.detail(category,identity)
    if result is None:return None
    title=result['row']['name']
    key=json.dumps([result['source_identity'],identity],ensure_ascii=True,sort_keys=True,separators=(',',':'))
    return {'kind':KINDS[category],'title':title,'event_id':identity,'variant_id':key}


def reference_target(content):
    if not isinstance(content,dict):return None
    category=next((category for category,kind in KINDS.items()if content.get('kind')==kind),None)
    identity=content.get('event_id');canonical=note_for(category,identity)
    if canonical is None or any(content.get(field)!=canonical[field]for field in('kind','title','event_id','variant_id')):return None
    return category,identity
