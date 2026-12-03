"""Manual exact-entity Hanko reader with owned state and separate source text."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QComboBox, QPushButton, QPlainTextEdit, QTabWidget)
from rouge.ui.enemy_dialog import EnemyMechanismDialog, enemy_portrait, show_enemy_portrait
from rouge.data_ref import current_hanko as model
from rouge.ui.branch_choice import BranchChoice
from rouge.ui.boss_hunt_view import _technical_json
from rouge.ui.ui_state import replace_text
from rouge.ui.mechanism_reading import MechanismTextBrowser, replace_mechanism_text


class CurrentHankoPanel(QWidget):
    def __init__(self, stage_id, enemy_key=None, parent=None):
        super().__init__(parent)
        self.stage_id = stage_id; self.entry_key = enemy_key; self.result = None
        self.selected_key = None; self._view_key = None; self._initial = True
        layout = QVBoxLayout(self)
        self.notice = QLabel(model.NOTICE); self.notice.setWordWrap(True)
        self.refresh_button = QPushButton('重新核对本关机制资料')
        self.entity_combo = QComboBox()
        self.entity_combo.setAccessibleName('本关首领与独立烟雾实体')
        self.entities = BranchChoice(self.entity_combo, [], overview_label='总览（本关相关实体）',
                                     placeholder='请选择本关的首领或烟雾弹')
        self.portrait = QLabel(); self.portrait.setMinimumSize(74,74)
        self.portrait.setAlignment(Qt.AlignmentFlag.AlignCenter)
        from rouge.ui.mechanism_reader_header import MechanismReaderHeader
        self.reading_header = MechanismReaderHeader(self.notice, self.entities, self.portrait, self.refresh_button)
        layout.addWidget(self.reading_header)
        bar = QHBoxLayout(); self.topic = QComboBox(); self.topic.setAccessibleName('当前实体的机制分支')
        self.related = QComboBox(); self.related.setAccessibleName('本关独立关联实体')
        self.related_button = QPushButton('查看这份关联实体')
        bar.addWidget(self.topic, 1); bar.addWidget(self.related, 1); bar.addWidget(self.related_button); layout.addLayout(bar)
        self.tabs = QTabWidget(); self.player = MechanismTextBrowser(); self.technical = QPlainTextEdit()
        for area, label in ((self.player, '怎样触发、效果与限制'), (self.technical, '原始资料（调试）')):
            area.setReadOnly(True); self.tabs.addTab(area, label)
        layout.addWidget(self.tabs, 1)
        self.status = QLabel(); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.refresh_button.clicked.connect(self.refresh_reference)
        self.entity_combo.currentIndexChanged.connect(self._entity_changed)
        self.topic.currentIndexChanged.connect(self._topic_changed)
        self.related_button.clicked.connect(self.follow_related)
        self.refresh_reference()

    def clear_reference(self):
        self.result = None; self.selected_key = None; self._view_key = None
        self.entry_key = None; self._initial = False
        self.entities.set_groups([], emit=False)
        for control in (self.topic, self.related):
            block = control.blockSignals(True); control.clear(); control.blockSignals(block)
        self.related_button.setEnabled(False); self.portrait.clear(); self.portrait.hide(); self.status.clear()
        replace_text(self.player, model.UNAVAILABLE, preserve=False)
        replace_text(self.technical, '', preserve=False); self.tabs.setCurrentIndex(0)

    def refresh_reference(self, *_):
        fresh = model.reference(self.stage_id, self.entry_key)
        if fresh is None: self.clear_reference(); return False
        keep = self.result is not None and self.result['source_identity'] == fresh['source_identity']
        key = self.entity_combo.currentData() if keep else None
        if self._initial: key = self.entry_key; self._initial = False
        self.result = fresh
        pictures = {}
        groups = []
        for actor_kind, label in (('boss', '本关首领'), ('smoke', '独立烟雾实体')):
            target_kind = actor_kind == 'smoke'
            items = []
            for row in fresh['rows']:
                if (row['actor'] == 'smoke') != target_kind: continue
                picture = enemy_portrait(row['enemy']['portrait'])
                pictures[row['key']] = picture
                icon = QIcon(picture) if not picture.isNull() else QIcon()
                items.append((row['enemy']['name'] + ' · 引用' + str(row['reference_index'] + 1), row['key'], icon))
            groups.append((label, items))
        block = self.entity_combo.blockSignals(True); self.entities.set_groups(groups, emit=False)
        if key is not None: self.entities.select_value(key, emit=False)
        self.entity_combo.blockSignals(block)
        self._entity_changed(preserve=keep, pictures=pictures)
        return True

    def _entity_changed(self, *_, preserve=False, pictures=None):
        key = self.entity_combo.currentData(); keep = preserve and key == self.selected_key
        old_topic = self.topic.currentData() if keep else None
        old_related = self.related.currentData() if keep else None
        self.selected_key = key
        row = model.entity(self.result, key)
        for control in (self.topic, self.related): control.blockSignals(True); control.clear()
        self.topic.addItem('先看要点与适用限制', None)
        for topic, label in model.topics(self.result, key, prepared_entity=row): self.topic.addItem(label, topic)
        self.topic.setCurrentIndex(max(0, self.topic.findData(old_topic)))
        self.related.addItem('选择本关的另一份准确实体', None)
        for request in model.related_entities(self.result, key, prepared_entity=row): self.related.addItem(request['name'], request)
        self.related.setCurrentIndex(max(0, self.related.findData(old_related)))
        for control in (self.topic, self.related): control.blockSignals(False)
        self.related_button.setEnabled(key is not None and self.related.count() > 1)
        self.portrait.setVisible(row is not None)
        if row:
            picture = pictures[row['key']] if pictures is not None else enemy_portrait(row['enemy']['portrait'])
            show_enemy_portrait(self.portrait, picture, '这份准确辅助实体没有独立图片；不借用其它图标。' if row['actor'] == 'smoke' else '此准确引用的图片无法核对。', edge=74)
        else:
            self.portrait.clear()
        self.status.clear(); self._topic_changed(prepared_entity=row)

    def _topic_changed(self, *_, prepared_entity=...):
        row = model.entity(self.result, self.selected_key) if prepared_entity is ... else prepared_entity
        topic = self.topic.currentData()
        identity = (self.result['source_identity'], self.stage_id, self.selected_key, topic) if self.result else None
        keep = identity == self._view_key
        card = model.selected_card(self.result, self.selected_key, topic, prepared_entity=row)
        replace_mechanism_text(self.player, model.player_text(self.result, self.selected_key, topic, prepared_entity=row, prepared_card=card), preserve=keep,
            details=self.notice, follow_change=self.sender() is self.topic, heading='【完整文献参考 · ' + card['title'] + '】' if card else None)
        technical = {'stage_id': self.stage_id, 'level_key': self.result['level_key'],
                     'source_identity': self.result['source_identity'], 'current_reference': row,
                     'current_complete_stage': self.result['data']['originals']['stages'][self.stage_id],
                     'selected_document_card': card,
                     'complete_actor_source_cards': self.result['materials']['actors'].get(row['actor']) if row else None,
                     'actual_smoke_cells': None, 'actual_skill_time': None, 'numeric_model_added': False} if self.result else {}
        replace_text(self.technical, _technical_json(technical), preserve=keep)
        if not keep: self.tabs.setCurrentIndex(0)
        self._view_key = identity

    def follow_related(self):
        request = self.related.currentData()
        target = model.resolve_related(self.result, self.selected_key, request)
        if target is None:
            self.clear_reference(); self.status.setText('关联入口无法重新核对，旧实体和招式已清除；恢复后请手动选择。'); return False
        return self.entities.select_value(target['enemy_key'])




class CurrentHankoDialog(EnemyMechanismDialog):
    def __init__(self, stage_id, enemy_key=None, parent=None):
        super().__init__(parent); self.setWindowTitle('汉科与烟雾 · 本关准确实体和机制')
        layout = QVBoxLayout(self); self.panel = CurrentHankoPanel(stage_id, enemy_key, self); layout.addWidget(self.panel)
        from rouge.ui.chrome.reference_style import prepare_reference_window
        prepare_reference_window(self,760,600)
