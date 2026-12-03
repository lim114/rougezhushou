"""Exact manual reference notes, separate from last-read game scene notes."""


from rouge.data_ref.note_targets import KINDS, note_for, reference_target
def request_note_source(dialog):
    if reference_target(dialog.content)is not None:dialog.openReference.emit(dict(dialog.content))
    else:dialog.reference_button.hide();dialog.status.setText('原固定资料暂时无法核对；笔记仍保留，未借用同名条目。')

def open_note(window,content):
    if reference_target(content)is None:
        window.player_notes.status.setText('所选固定资料暂时无法核对，未切换已有笔记。');return False
    window.show_compact();return window.compact_window.open_saved_note(content)

def open_reference(window,content):
    target=reference_target(content)
    if target is None:
        window.player_notes.status.setText('笔记对应资料暂不可用。');return False
    from rouge.ui.player_note_reference import open_shared
    opened=open_shared(window,content,target)
    if opened is not None:return opened
    category,identity=target;panel=window.reference_panel(category)
    if panel is None:return False
    panel.search.clear()
    if category=='stages':panel.stage_floor.setCurrentIndex(0);panel.stage_kind.setCurrentIndex(0)
    panel.scope.setCurrentIndex(panel.scope.findData(False));panel.refresh_reference()
    from PySide6.QtCore import Qt
    for index in range(panel.entries.count()):
        item=panel.entries.item(index)
        if item.data(Qt.ItemDataRole.UserRole)==identity:
            panel.entries.setCurrentRow(index)
            if panel.result is None or note_for(category,identity)!=content:return False
            window.show();window.raise_();window.activateWindow();return True
    panel.entries.setCurrentRow(-1);return False

def install(window):
    notes=window.player_notes;notes.openReference.connect(lambda content:open_reference(window,content))
    if window.diagnostic_layout:return
    def context(reader):
        row=(reader.result or{}).get('row',{});return note_for(row.get('category'),row.get('id'))
    for panel in window.common_reference_panels.values():
        if not any(category in KINDS for category in panel.allowed_categories):continue
        action=panel.query_menu.menu.addAction('为所选固定资料写笔记');action.setVisible(False);panel.reference_note_action=action
        def sync(reader=panel,entry=action):entry.setVisible(context(reader)is not None)
        def request(_checked=False,reader=panel):
            content=context(reader)
            if content is not None:
                window.show_compact();window.compact_window.open_saved_note(content)
        panel.query_menu.menu.aboutToShow.connect(sync);action.triggered.connect(request)

