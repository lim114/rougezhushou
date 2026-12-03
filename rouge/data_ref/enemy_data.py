
from rouge.data_ref.knowledge_store import cached_table
from rouge.data_ref.knowledge_store import data_json

@cached_table
def panel_data():
    return data_json('enemy-panel-reference')
