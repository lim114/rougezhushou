
from rouge.data_ref.knowledge_store import cached_table
from rouge.data_ref.knowledge_store import data_json
from rouge.data_ref.node_original import _original

@cached_table
def reference_data():
    return data_json('base-settlement-reference')


def _data():
    data=reference_data()
    if data['original_source']['sha256']!=_original()['source']['game_data']['sha256']:
        raise ValueError('基础结算原件版本已变化，需要重新绑定关卡身份与来源范围。')
    return data
