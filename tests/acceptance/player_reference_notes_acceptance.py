from copy import deepcopy
from unittest.mock import patch
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest

def check(window,gui,require):
    from rouge.data_ref import expansion_reference as model
    from rouge.data_ref.note_targets import note_for
    from rouge.ui.player_reference_notes import open_reference
    before=deepcopy(window.run.state);rows=model.rows('stages',changes_only=False);first=next(row for row in rows if row['name'].strip());context=note_for('stages',first['id'])
    panel=window.reference_panel('stages');panel.search.clear();panel.stage_floor.setCurrentIndex(0);panel.stage_kind.setCurrentIndex(0);panel.refresh_reference()
    for index in range(panel.entries.count()):
        if panel.entries.item(index).data(Qt.ItemDataRole.UserRole)==first['id']:panel.entries.setCurrentRow(index);break
    window.show_compact();bar=window.compact_window;bar.open_full(panel)
    gui.processEvents();menu=panel.query_menu.menu;menu.popup(panel.query_menu.button.mapToGlobal(QPoint(0,panel.query_menu.button.height())));gui.processEvents();action=panel.reference_note_action
    require(action.isVisible()and not menu.actionGeometry(action).isEmpty(),'exact_selected_reference_note_is_real_visible_menu_entry')
    QTest.mouseClick(menu,Qt.MouseButton.LeftButton,pos=menu.actionGeometry(action).center());gui.processEvents();notes=window.player_notes
    require(notes.isVisible()and notes.content==context,'actual_menu_click_opens_exact_versioned_manual_note')
    notes.editor.setPlainText('# 固定关卡笔记\n\n- 注意入口与机制');require(notes.save(),'manual_reference_note_saved_only_to_owned_temporary_folder')
    save_status=notes.status.text()
    host=bar.reference_window;notebook=bar.recent_notes_popup
    notebook.panel.more.setChecked(True);gui.processEvents()
    require(notes.reference_button.isVisible(),'manual_note_has_exact_reference_return_entry')
    notes.editor.insertPlainText('\n尚未保存');key=notes.key;notes.reference_button.click();gui.processEvents()
    require(host.pages.currentWidget() is notebook,'dirty_note_blocks_source_navigation_until_saved')
    require(notes.key==key and notes.dirty,'source_navigation_does_not_discard_or_rebind_unsaved_note')
    with patch.object(model,'packet',return_value=None):
        require(not open_reference(window,context),'lost_source_does_not_open_same_name_alternative')
        require(notes.key==key and notes.dirty,'source_loss_preserves_personal_edit')
    notes.discard();notes.reference_button.click();gui.processEvents();reader=host.pages.currentWidget()
    require(host.isVisible() and reader.source_parent is notebook and reader.panel.stage_id==first['id'],'note_source_button_selects_exact_reference_row')
    require(bar.open_note_library(),'saved_note_library_opens')
    gui.processEvents();library=bar.note_library;library.refresh()
    row=next((i for i,item in enumerate(library.rows) if item['content']==context),None)
    require(row is not None,'saved_note_library_lists_exact_context: '+save_status)
    library.entries.setCurrentRow(row)
    require(library.reference_button.isEnabled(),'saved_reference_note_library_exposes_verified_return')
    library.reference_button.click();gui.processEvents();reader=host.pages.currentWidget()
    require(host.isVisible() and reader.source_parent is bar.note_library_page and reader.panel.stage_id==first['id'],'library_link_returns_to_same_fixed_reference')
    window.show_compact();bar.open_saved_note(context);notes.pages.setCurrentIndex(1);notes.refresh_preview();window.player_validation_target=notes
    require(window.run.state==before,'manual_reference_note_never_changes_current_run_or_scene')

