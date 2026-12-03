"""Reuse verified event/stage readers alongside the compact exploration map."""


from rouge.ui.chrome.popover import ToolPopover
from rouge.ui.chrome.reference_style import REFERENCE_STYLE
def make_reader(kind,record,parent,*,historical=False,config=None,page_owner=None):
    if kind=='battle':
        identity=record['id']
        from rouge.ui.current_battle_view import CurrentBattlePanel,size_battle_window
        panel=CurrentBattlePanel(identity)
        if panel.result is None:panel.deleteLater();return None
        if config is not None and not historical:panel.set_context(config)
        title=panel.result['name']+' · 固定作战预览'
        if page_owner is None:
            dialog=ToolPopover(title,panel,parent,object_name='mapReferenceWindow',extra_style=REFERENCE_STYLE)
        else:
            from rouge.ui.player_reference_window import ToolPage
            dialog=ToolPage(title,panel,page_owner,object_name='mapReferenceWindow',extra_style=REFERENCE_STYLE)
        dialog.panel=panel;size_battle_window(dialog)
        dialog.finished.connect(panel._close_readers)
        return dialog
    if kind=='event':
        from rouge.data_ref.current_node_readers import binding_for
        from rouge.ui.current_node_readers_view import make_dialog
        binding=binding_for(record)
        return make_dialog(binding,parent,historical=historical,page_owner=page_owner)if binding else None
    return None
