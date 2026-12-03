"""Technology references and explicitly edited account-labelled records."""
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget)
from rouge.data_ref.technology import format_technology, technology_labels, technology_nodes
from rouge.core.constants import STATUS_LABELS
from rouge.storage.technology_state import TechnologyState


class TechnologyReferencePanel(QWidget):
    def __init__(self, parent=None, *, account_path=None):
        super().__init__(parent)
        self.account_state = TechnologyState(account_path)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('沉沦者的黑流树海 · 长期科技资料'))
        scope = QLabel('选择与游戏账户对应的资料档案，逐项手动记录科技解锁状态。当前不自动读取账户，也不将科技效果加入计算。' + ('已保存资料在下次启动和开始新局后保留。' if account_path is not None else ''))
        scope.setWordWrap(True); layout.addWidget(scope)
        profiles = QHBoxLayout()
        self.profiles = QComboBox(); profiles.addWidget(self.profiles, 1)
        self.new_profile_name = QLineEdit(); self.new_profile_name.setPlaceholderText('新资料档案名称（区分不同账户）')
        self.create_profile_button = QPushButton('新建资料档案')
        profiles.addWidget(self.new_profile_name, 1); profiles.addWidget(self.create_profile_button)
        layout.addLayout(profiles)
        self.upgrade_planner_button=QPushButton('核对自动资格与所选科技费用')
        self.upgrade_planner_button.clicked.connect(self.open_upgrade_planner)
        layout.addWidget(self.upgrade_planner_button);self.upgrade_planner_window=None
        self.summary = QLabel(); self.summary.setWordWrap(True); layout.addWidget(self.summary)
        self.persistence = QLabel(); self.persistence.setWordWrap(True); layout.addWidget(self.persistence)
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索科技名称或效果资料')
        layout.addWidget(self.search)
        self.status_filter = QComboBox()
        for label, status in (('全部科技', None), ('尚未知', 'unknown'), ('已解锁（手动）', 'unlocked'), ('未解锁（手动）', 'locked')):
            self.status_filter.addItem(label, status)
        layout.addWidget(self.status_filter)
        self.nodes = QComboBox(); layout.addWidget(self.nodes)
        edits = QHBoxLayout()
        self.status_buttons = {}
        for status in ('unlocked', 'locked', 'unknown'):
            button = QPushButton('手动记录：' + STATUS_LABELS[status])
            button.clicked.connect(lambda _checked=False, value=status: self.record_status(value))
            self.status_buttons[status] = button; edits.addWidget(button)
        layout.addLayout(edits)
        self.technical = QCheckBox('显示技术资料（原始标识与来源）')
        layout.addWidget(self.technical)
        self.text = QPlainTextEdit(); self.text.setReadOnly(True)
        from rouge.ui.squad_account_view import SquadAccountPanel
        self.squad_plan = SquadAccountPanel(self.account_state)
        self.reference_tabs = QTabWidget()
        self.reference_tabs.addTab(self.text, '科技详情')
        self.reference_tabs.addTab(self.squad_plan, '强化分队条件清单')
        layout.addWidget(self.reference_tabs, 1)
        self.squad_plan.technology_requested.connect(self.show_technology)
        self.search.textChanged.connect(self.populate)
        self.status_filter.currentIndexChanged.connect(self.populate)
        self.profiles.currentIndexChanged.connect(self.select_profile)
        self.create_profile_button.clicked.connect(self.create_profile)
        self.nodes.currentIndexChanged.connect(self.render)
        self.technical.toggled.connect(self.render)
        self.populate_profiles(); self.populate()

    def open_upgrade_planner(self):
        from rouge.data_ref.p2_technology_upgrade import capture_account_reference
        from rouge.ui.p2_technology_upgrade_view import TechnologyUpgradePlannerDialog
        if self.upgrade_planner_window:self.upgrade_planner_window.close()
        self.upgrade_planner_window=TechnologyUpgradePlannerDialog(capture_account_reference(self.account_state),self)
        self.upgrade_planner_window.show()

    def populate_profiles(self):
        self.profiles.blockSignals(True); self.profiles.clear()
        for profile in self.account_state.profiles():
            self.profiles.addItem(profile['name'], profile['id'])
        self.profiles.setCurrentIndex(self.profiles.findData(self.account_state.selected_profile))
        self.profiles.blockSignals(False)

    def show_technology(self, identity):
        with QSignalBlocker(self.search), QSignalBlocker(self.status_filter):
            self.search.clear(); self.status_filter.setCurrentIndex(0)
        self.populate()
        self.nodes.setCurrentIndex(self.nodes.findData(identity))
        self.reference_tabs.setCurrentIndex(0)

    def select_profile(self, *_args):
        identity = self.profiles.currentData()
        if identity is not None:
            self.account_state.select_profile(identity)
            self.populate()

    def create_profile(self):
        try:
            self.account_state.create_profile(self.new_profile_name.text())
        except ValueError as error:
            self.persistence.setText(str(error)); return
        self.new_profile_name.clear(); self.populate_profiles(); self.populate()

    def record_status(self, status):
        identity = self.nodes.currentData()
        if identity is not None:
            self.account_state.set_status(identity, status)
            self.populate()

    def populate(self, *_args):
        selected = self.nodes.currentData(); labels = technology_labels()
        status_filter = self.status_filter.currentData()
        self.nodes.blockSignals(True); self.nodes.clear()
        for node in technology_nodes(self.search.text()):
            state = self.account_state.view(node['buffId'], prepared_node=node)['status']
            if status_filter is not None and state != status_filter:
                continue
            label = labels[node['buffId']]
            if state != 'unknown': label += '（手动：' + STATUS_LABELS[state] + '）'
            self.nodes.addItem(label, node['buffId'])
        index = self.nodes.findData(selected)
        if index >= 0: self.nodes.setCurrentIndex(index)
        self.nodes.blockSignals(False); self.render()

    def render(self, *_args):
        node_id = self.nodes.currentData()
        counts = self.account_state.counts()
        self.summary.setText(f"本档案{len(self.account_state.known_ids)}项科技：已解锁{counts['unlocked']}、未解锁{counts['locked']}、未知{counts['unknown']}；当前筛选{self.nodes.count()}项。")
        self.persistence.setText(self.account_state.persistence_notice())
        self.squad_plan.refresh()
        for button in self.status_buttons.values(): button.setEnabled(node_id is not None)
        self.text.setPlainText(format_technology(node_id, technical=self.technical.isChecked(), account_state=self.account_state)
                               if node_id else '没有匹配的长期科技资料。')
