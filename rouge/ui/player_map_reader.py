"""Reuse verified event/stage readers alongside the compact exploration map."""


def make_reader(kind,record,parent,*,historical=False,config=None,page_owner=None):
    if kind=='battle':
        from rouge.ui.current_battle_view import make_battle_reader
        return make_battle_reader(record['id'], parent, historical=historical, config=config, page_owner=page_owner)
    if kind=='event':
        from rouge.data_ref.current_node_readers import binding_for
        from rouge.ui.current_node_readers_view import make_dialog
        binding=binding_for(record)
        return make_dialog(binding,parent,historical=historical,page_owner=page_owner)if binding else None
    return None
