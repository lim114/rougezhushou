"""Own local notes only, indexed by the existing exact content key."""



from rouge.storage.note_library import NoteLibrary
from PySide6.QtCore import Signal,Qt,QTimer
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QLineEdit,QListWidget,QListWidgetItem,QPushButton,QSplitter
class NoteLibraryPanel(QWidget):
    openContext=Signal(object)
    openReference=Signal(object)
    def __init__(self,folder,parent=None,*,defer_population=False):
        super().__init__(parent);self.library=NoteLibrary(folder);self.rows=[];body=QVBoxLayout(self)
        from rouge.ui.player_note_style import NOTE_STYLE
        from rouge.ui.chrome.player_theme import apply_theme
        self.setObjectName('sceneNotesLibrary');apply_theme(self,extra=NOTE_STYLE)
        self.notice=QLabel('本机场景笔记');self.notice.setWordWrap(True);body.addWidget(self.notice);self.search=QLineEdit();self.search.setPlaceholderText('搜索场景名称或笔记内容');body.addWidget(self.search)
        from rouge.ui.player_note_preview import NotePreview
        self.split=QSplitter(Qt.Orientation.Horizontal);self.entries=QListWidget();self.entries.setMinimumWidth(130);self.split.addWidget(self.entries);self.detail=NotePreview(folder=self.library.folder);self.detail_key=None;self.split.addWidget(self.detail);self.split.setStretchFactor(1,2);self.split.setChildrenCollapsible(False);body.addWidget(self.split,1)
        from rouge.ui.flow_layout import FlowLayout
        actions=QWidget();row=FlowLayout(actions);self.open_button=QPushButton('编辑笔记');row.addWidget(self.open_button);self.reference_button=QPushButton('查看对应资料');row.addWidget(self.reference_button);body.addWidget(actions);self.reference_button.clicked.connect(self.open_reference)
        for action in (self.open_button,self.reference_button):action.setAutoDefault(False)
        self.search_timer=QTimer(self);self.search_timer.setSingleShot(True);self.search_timer.setInterval(150);self.search_timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _:self.search_timer.start());self.search.returnPressed.connect(self.refresh);self.entries.currentItemChanged.connect(self.selected);self.open_button.clicked.connect(self.open_selected)
        if not defer_population:self.refresh()
    def refresh(self,*_):
        self.search_timer.stop()
        old=self.entries.currentItem();identity=old.data(Qt.ItemDataRole.UserRole)if old else None;offset=self.entries.verticalScrollBar().value()
        query=self.search.text()
        try:
            self.rows=self.library.rows(query)
        except(OSError,ValueError)as error:self.rows=[];self.notice.setText(str(error))
        else:self.notice.setText(f'共{len(self.rows)}条笔记'+(f' · {len(self.library.issues)}份文件读取异常'if self.library.issues else''))
        from rouge.ui.player_note_selector import catalogue_snapshot
        from rouge.storage.note_store import content_key
        labels={content_key(row['context']):row for row in catalogue_snapshot()['rows']}if self.rows else{}
        self.entries.blockSignals(True);self.entries.clear()
        for i,row in enumerate(self.rows):
            reference=labels.get(row['key']);label=reference['label']if reference and reference['context']==row['content']else row['title']
            path=str(row['path']);item=QListWidgetItem(label);item.setData(Qt.ItemDataRole.UserRole,path);item.setData(Qt.ItemDataRole.UserRole+1,i);self.entries.addItem(item)
            if path==identity:self.entries.setCurrentItem(item)
        self.entries.verticalScrollBar().setValue(offset);self.entries.blockSignals(False);self.selected()
        return True
    def selected(self,*_):
        item=self.entries.currentItem();row=self.rows[item.data(Qt.ItemDataRole.UserRole+1)]if item else None
        text=row['text']if row else'选择一条本机笔记。'
        key=str(row['path'])if row else None
        self.detail.read_markdown(text,preserve=key==self.detail_key);self.detail_key=key
        self.open_button.setEnabled(bool(row and row['content']))
        from rouge.data_ref.note_targets import reference_target
        self.reference_button.setEnabled(bool(row and reference_target(row['content'])is not None))
    def open_reference(self):
        from rouge.data_ref.note_targets import reference_target
        content=self.reference_context()
        if reference_target(content)is not None:self.openReference.emit(content)
        else:self.reference_button.setEnabled(False)
    def open_selected(self):
        content=self.reference_context()
        if content:self.openContext.emit(content)
    def reference_context(self):
        item=self.entries.currentItem();row=self.rows[item.data(Qt.ItemDataRole.UserRole+1)]if item else None
        return row['content']if row else None
    def hideEvent(self,event):self.search_timer.stop();super().hideEvent(event)
