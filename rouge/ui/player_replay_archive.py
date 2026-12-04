"""Manual history and portable, process-local replay selection."""
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from rouge.core.formatting import observation_time
from rouge.data_ref.catalog import operator_profiles
from rouge.data_ref.run_settings import config_data
from rouge.engine.statistics_samples import sample_binding
from rouge.ui.run_share import INVENTORY, confirmed_ids, encode_share, read_share, run_summary
from rouge.ui.player_history_store import RunHistoryStore
from rouge.ui.player_note_export import publish_bytes
from rouge.ui.player_personal_statistics import PersonalStatisticsPage
from rouge.ui.player_replay_nodes import zone_label
from rouge.ui.view_catalog import portrait_icon


EXTERNAL_LABEL = '外部导入分享 · 只读复盘'


def attach_history(panel, body):
    panel.history_store = RunHistoryStore(Path(panel.run.file).parent / 'run-history')
    panel.archives = {}
    panel.imported_share = None
    panel.history_issues = []
    panel.archive_page = QWidget()
    page = QVBoxLayout(panel.archive_page)
    toolbar = QHBoxLayout()
    panel.reload_history_button = QPushButton('重新读取本机历史')
    panel.import_share_button = QPushButton('导入单局分享')
    toolbar.addWidget(panel.reload_history_button)
    toolbar.addStretch()
    toolbar.addWidget(panel.import_share_button)
    page.addLayout(toolbar)
    panel.history_status = QLabel()
    panel.history_status.setWordWrap(True)
    page.addWidget(panel.history_status)
    panel.session_cards = QListWidget()
    panel.session_cards.setObjectName('historySessionCards')
    panel.session_cards.setWordWrap(True)
    panel.session_cards.setAccessibleName('本机对局与当前打开的外部分享')
    panel.session_cards.setStyleSheet(
        '#historySessionCards{background:#f5f5f7;border:0;}'
        '#historySessionCards::item{background:transparent;margin:4px;padding:0;}'
        '#historySessionCards::item:selected{background:#c7ddda;border-radius:15px;}'
        '#replaySessionCard{background:white;border:1px solid #dedee5;border-radius:13px;}'
    )
    page.addWidget(panel.session_cards, 1)
    panel.cards_signature = None
    panel.sessions.hide()

    header = QHBoxLayout()
    panel.history_list_button = QPushButton('‹ 对局列表')
    panel.reading_label = QLabel()
    panel.reading_label.setWordWrap(True)
    panel.export_share_button = QPushButton('导出单局分享')
    panel.history_scope_button = QPushButton('记录说明')
    panel.history_scope_button.setCheckable(True)
    panel.history_views_button = QPushButton('更多记录')
    panel.history_views_button.setCheckable(True)
    header.addWidget(panel.history_list_button)
    header.addWidget(panel.reading_label, 1)
    panel.share_summary_button = QPushButton('分享摘要')
    header.addWidget(panel.share_summary_button)
    header.addWidget(panel.export_share_button)
    header.addWidget(panel.history_scope_button)
    header.addWidget(panel.history_views_button)
    body.insertLayout(1, header)
    panel.notice.hide()
    panel.nodes.notice.hide()
    panel.tabs.tabBar().hide()
    panel.history_scope_button.toggled.connect(panel.nodes.notice.setVisible)
    panel.history_views_button.toggled.connect(panel.tabs.tabBar().setVisible)
    panel.history_list_button.clicked.connect(lambda: panel.tabs.setCurrentWidget(panel.archive_page))
    panel.session_cards.itemClicked.connect(lambda item: open_session(panel, item.data(Qt.ItemDataRole.UserRole)))
    panel.session_cards.itemActivated.connect(lambda item: open_session(panel, item.data(Qt.ItemDataRole.UserRole)))
    panel.reload_history_button.clicked.connect(lambda: reload_history(panel))
    panel.import_share_button.clicked.connect(lambda: choose_import(panel))
    panel.share_summary_button.clicked.connect(
        lambda: panel.tabs.setCurrentWidget(
            panel.nodes if panel.tabs.currentWidget() is panel.share_inventory else panel.share_inventory))
    panel.export_share_button.clicked.connect(lambda: choose_export(panel))
    panel.sessions.currentIndexChanged.connect(panel.refresh)

    reload_history(panel, initial=True)
    panel.statistics = PersonalStatisticsPage(panel.history_store)
    panel.tabs.addTab(panel.statistics, '个人统计')
    panel.statistics.archiveRequested.connect(lambda binding: open_statistics_archive(panel, binding))
    panel.tabs.addTab(panel.archive_page, '对局列表')
    panel.history_scope_button.toggled.connect(lambda: refresh_reading_header(panel))
    panel.tabs.currentChanged.connect(lambda: refresh_reading_header(panel))
    refresh_reading_header(panel)


def refresh_reading_header(panel):
    page = panel.tabs.currentWidget()
    identity = panel.sessions.currentData()
    reading = page is not panel.archive_page
    statistics = page is panel.statistics
    external = identity == 'external'
    panel.history_list_button.setVisible(reading)
    panel.reading_label.setVisible(reading)
    panel.history_scope_button.setVisible(reading and not statistics)
    panel.notice.setVisible(reading and not statistics and panel.history_scope_button.isChecked())
    panel.share_summary_button.setVisible(reading and external and not statistics)
    panel.share_summary_button.setText('逐层复盘' if page is panel.share_inventory else '分享摘要')
    panel.export_share_button.setVisible(reading and not statistics and
                                        (identity == 'current' or identity in panel.archives))
    if statistics:
        label = '个人统计 · 本机归档'
    elif external:
        label = EXTERNAL_LABEL
    elif identity == 'current':
        label = '当前对局 · 已读片段'
    elif identity in panel.archives:
        label = '本机历史 · 已读片段'
    else:
        label = '此前历史暂不可用，请重新选择'
    panel.reading_label.setText(label)
    panel.reading_label.setStyleSheet(
        'color:#783b13;background:#fff0d5;border-radius:8px;padding:5px;font-weight:700;'
        if external and not statistics else '')


def open_session(panel, identity):
    index = panel.sessions.findData(identity)
    if index < 0:
        return
    panel.sessions.setCurrentIndex(index)
    panel.tabs.setCurrentWidget(panel.nodes)
    if panel.nodes.rows and panel.nodes.entries.currentItem() is None:
        zone = panel.nodes.rows[-1]['zone_id']
        panel.nodes.floors.setCurrentIndex(max(0, panel.nodes.floors.findData(zone)))
        panel.nodes.entries.setCurrentRow(panel.nodes.entries.count() - 1)


def choose_export(panel):
    identity = panel.sessions.currentData()
    if identity != 'current' and identity not in panel.archives:
        return
    state = selected_state(panel)
    path, _ = QFileDialog.getSaveFileName(
        panel, '导出所选单局分享', '单局复盘分享.json', '复盘分享 (*.json)',
        options=QFileDialog.Option.DontConfirmOverwrite)
    if not path:
        return
    try:
        raw = encode_share(state)
        try:
            receipt = publish_bytes(raw, path, suffixes=('.json',))
        except FileExistsError:
            answer = QMessageBox.question(panel, '覆盖现有文件？', '同名文件已存在。覆盖该文件？')
            if answer != QMessageBox.StandardButton.Yes:
                return
            receipt = publish_bytes(raw, path, overwrite=True, suffixes=('.json',))
    except (OSError, ValueError) as error:
        QMessageBox.warning(panel, '未导出分享', str(error))
        return
    QMessageBox.information(panel, '已导出单局分享', receipt['warning'] or '分享文件已保存在所选位置。')


def choose_import(panel):
    path, _ = QFileDialog.getOpenFileName(panel, '打开单局分享', '', '复盘分享 (*.json)')
    if not path:
        return
    try:
        share = read_share(path)
    except (OSError, ValueError) as error:
        QMessageBox.warning(panel, '无法打开分享', str(error))
        return
    panel.imported_share = share
    if panel.sessions.findData('external') < 0:
        panel.sessions.addItem(EXTERNAL_LABEL, 'external')
    elif panel.sessions.currentData() == 'external':
        panel.refresh()
    open_session(panel, 'external')


def _local_card(state, title):
    summary = run_summary(state)
    return title, summary, tuple(confirmed_ids(state, 'operators'))


def _held_label(summary):
    count = summary['confirmed_relics']
    if count is None:
        return '未读到'
    return f'{count} 件' if summary['inventory_complete'] else f'至少 {count} 件'


def _card_lines(title, summary):
    squad = config_data()['squads'].get(summary['squad'], {}).get('name') or '分队未读到'
    grade = summary['difficulty']
    difficulty = '保密等级未读到' if grade is None else f'保密等级 {grade}'
    zone = zone_label(summary['zone']) if summary['zone'] else '区域未读到'
    return (
        title,
        f'{squad} · {difficulty}',
        f'{zone}  |  结局未读到',
        f'结算分未读到 · 已确认藏品 {_held_label(summary)} · 读取记录 {summary["reading_count"]} 条',
    )


def _card_widget(lines, summary, crew):
    frame = QFrame()
    frame.setObjectName('replaySessionCard')
    frame.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(13, 10, 13, 10)
    layout.setSpacing(3)
    top = QHBoxLayout()
    details = QVBoxLayout()
    for index, text in enumerate(lines[:3]):
        label = QLabel(text)
        label.setWordWrap(True)
        if index == 0:
            label.setStyleSheet('font-weight:700;')
        details.addWidget(label)
    top.addLayout(details, 1)
    for label, value in (('结算分', '未读到'), ('已确认藏品', _held_label(summary)),
                         ('读取记录', f'{summary["reading_count"]} 条')):
        block = QVBoxLayout()
        block.setSpacing(2)
        block.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        caption = QLabel(label)
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        number = QLabel(value)
        number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        number.setStyleSheet('font-weight:700;')
        block.addWidget(caption)
        block.addWidget(number)
        top.addLayout(block)
    layout.addLayout(top)
    roster = QHBoxLayout()
    roster.addWidget(QLabel(f'已确认在队 {len(crew)} 名' if crew else '队伍未读到'))
    profiles = operator_profiles()
    for identity in crew[:8]:
        name = profiles[identity]['name']
        icon = portrait_icon('operator', identity)
        face = QLabel(name[:1])
        face.setFixedSize(27, 27)
        face.setAlignment(Qt.AlignmentFlag.AlignCenter)
        face.setStyleSheet('background:#edf0f0;border-radius:5px;')
        if not icon.isNull():
            face.setPixmap(icon.pixmap(27, 27))
        face.setToolTip(name)
        roster.addWidget(face)
    if len(crew) > 8:
        roster.addWidget(QLabel(f'+{len(crew) - 8}'))
    roster.addStretch()
    layout.addLayout(roster)
    return frame


def refresh_cards(panel):
    started = observation_time(panel.run.state.get('started_at'))
    rows = [('current', _local_card(panel.run.state, '当前对局 · 开局 ' + started))] + panel.archive_card_rows
    if panel.imported_share is not None:
        run = panel.imported_share['run']
        rows.append(('external', (EXTERNAL_LABEL, run['summary'], tuple(run['confirmed']['operators']))))
    if rows != panel.cards_signature:
        panel.cards_signature = rows
        scroll = panel.session_cards.verticalScrollBar().value()
        panel.session_cards.blockSignals(True)
        panel.session_cards.clear()
        for identity, (title, summary, crew) in rows:
            lines = _card_lines(title, summary)
            item = QListWidgetItem('\n'.join(lines))
            item.setData(Qt.ItemDataRole.UserRole, identity)
            tooltip = '\n'.join((*lines, '已确认在队：' + ('、'.join(
                operator_profiles()[name]['name'] for name in crew) or '未读到')))
            item.setToolTip(tooltip)
            item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, tooltip)
            card = _card_widget(lines, summary, crew)
            item.setSizeHint(QSize(0, card.sizeHint().height() + 12))
            panel.session_cards.addItem(item)
            panel.session_cards.setItemWidget(item, card)
        panel.session_cards.verticalScrollBar().setValue(scroll)
        panel.session_cards.blockSignals(False)
    for index, (identity, _) in enumerate(rows):
        if identity == panel.sessions.currentData():
            panel.session_cards.setCurrentRow(index)


def open_statistics_archive(panel, binding):
    canonical = sample_binding(binding)
    if canonical is None or canonical != binding:
        return False
    reload_history(panel)
    identity = 'archive:' + binding['id']
    record = panel.archives.get(identity)
    if record is None or record.get('state_sha256') != binding['state_sha256']:
        panel.statistics.notice.setText('所选归档已更新或暂不可用，请重新读取统计后再选。')
        return False
    index = panel.sessions.findData(identity)
    if index < 0:
        return False
    panel.sessions.setCurrentIndex(index)
    panel.tabs.setCurrentIndex(0)
    return True


def reload_history(panel, initial=False):
    old = panel.sessions.currentData()
    panel.archives = {}
    error = None
    try:
        records, panel.history_issues = panel.history_store.records()
        panel.archives = {'archive:' + row['state']['id']: row for row in records}
    except (OSError, ValueError, TypeError, RecursionError) as problem:
        from rouge.ui.player_file_messages import file_issue
        panel.history_issues = []
        error = file_issue(problem)
        panel.history_status.setToolTip(str(problem))
    else:
        panel.history_status.setToolTip('')
    panel.sessions.blockSignals(True)
    panel.sessions.clear()
    panel.sessions.addItem('当前对局 · 最近读取', 'current')
    for identity, row in panel.archives.items():
        panel.sessions.addItem('本机历史 · ' + observation_time(row['state'].get('started_at')), identity)
    if panel.imported_share is not None:
        panel.sessions.addItem(EXTERNAL_LABEL, 'external')
    selected = panel.sessions.findData(old)
    if selected < 0 and old not in (None, 'current'):
        panel.sessions.addItem('此前历史暂不可用 · 请重新选择', 'unavailable')
        selected = panel.sessions.count() - 1
    panel.sessions.setCurrentIndex(max(0, selected))
    panel.sessions.blockSignals(False)
    panel.history_status.setText('本机历史暂时不可用：' + error if error else
                                 f'本机历史 {len(panel.archives)} 局 · 无法核对 {len(panel.history_issues)} 份')
    total = len(panel.archives)
    panel.archive_card_rows = [(identity, _local_card(row['state'], f"本机历史 · 第 {total-index} 局 · 归档于 {observation_time(row['created_at'])}"))
                               for index, (identity, row) in enumerate(panel.archives.items())]
    refresh_cards(panel)
    if not initial:
        panel.key = None
        panel.refresh()
        panel.statistics.refresh()


def selected_state(panel):
    identity = panel.sessions.currentData()
    if identity == 'current':
        return deepcopy(panel.run.state)
    if identity == 'external':
        share = panel.imported_share
        return {'id': ('external', share['sha256']), 'started_at': share['run']['summary']['started_at'],
                'history': deepcopy(share['run']['history'])}
    record = panel.archives.get(identity)
    return deepcopy(record['state']) if record else {'id': None, 'history': []}


def imported_inventory_text(share):
    run = share['run']
    started = observation_time(run['summary']['started_at'])
    lines = [EXTERNAL_LABEL, *_card_lines('分享摘要 · 开局 ' + started, run['summary']), '种子未读到', '']
    for group, name in (('operators', '在队干员'), ('relics', '持有藏品'), ('tactical_tools', '持有道具')):
        data = INVENTORY[group][0]()
        ids = run['confirmed'][group]
        complete = group != 'operators' and run['summary']['inventory_complete']
        scope = '' if complete else '（仅列已确认）'
        lines.append(name + scope + '：' + ('、'.join(data[identity]['name'] for identity in ids)
                                         or ('无' if complete else '未读到')))
    return '\n'.join(lines)


def snapshot_notice(panel, count, state):
    identity = panel.sessions.currentData()
    if identity == 'current':
        prefix = '当前对局'
    elif identity == 'external':
        prefix = EXTERNAL_LABEL
    elif identity in panel.archives:
        prefix = '本机历史（不会回写到当前对局）'
    else:
        return '此前历史暂时不可用，请手动选择可读取记录。'
    return f'{prefix} · {count} 条可回看的记录 · {observation_time(state.get("started_at"))}'
