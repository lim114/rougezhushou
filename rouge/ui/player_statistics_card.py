"""Local statistics card, with an offscreen image shared by preview and export."""
# Header/grouped-metric layout adapted from FrostN0v0/nonebot-plugin-skland
# 29a0e428c7df4a522cdcdb784784d514e2f86f04, rogue.html.jinja2.
# Copyright (c) 2025 FrostN0v0; MIT, see licenses/skland-card-MIT.txt.
from pathlib import Path

from PySide6.QtCore import Qt, QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from rouge.data_ref.catalog import catalog, operator_profiles
from rouge.engine.personal_statistics import statistics
from rouge.ui.chrome.popover import ToolPopover
from rouge.ui.reference_image import ReferenceImage
from rouge.ui.view_catalog import portrait_icon, relic_icon

TITLE = '我的黑流树海读取记录'
CARD_MEASURES = (
    ('gold', '平均源石锭', '锭'),
    ('relic_count', '平均收藏品栏数', '件'),
    ('parts_count', '平均零件箱件数', '件'),
    ('valuation', '平均总估价', ''),
    ('score', '平均结算分', '分'),
    ('real_domain', '平均实托邦', '次'),
)
PARTS_NOTE = '当前归档仅含零件总数，未含逐件清单。'
LIMITS = ('未读不按0计算。归档数不是通关场数，持有率不是掉落概率。',
          '游戏版本未完整记录。图片在本机生成，不会自动上传。')


def metric_rows(result):
    for key, name, unit in CARD_MEASURES:
        row = result['measures'].get(key)
        value = f'{row["mean"]:,.2f}' if row and row['mean'] is not None else '未读'
        count = row['sample_count'] if row else 0
        missing = row['missing_count'] if row else result['archive_count']
        yield name, value, unit if count else '', count, missing


def rate_text(row):
    value = f'{row["fraction"]:.1%}' if row['fraction'] is not None else '未读'
    note = (f'持有{row["held_count"]}局 / 完整清单{row["sample_count"]}局'
            f' · 排除清单不完整{row["excluded_incomplete_count"]}局')
    return value, note


def card_lines(result, scope, selected=None):
    # Preserve the plain-text projection for existing callers.
    if result is None:
        return None
    if selected is None:
        selected = {*result['measures'], 'relic'}
    lines = [TITLE, scope, f'本机归档样本：{result["archive_count"]}局（不是通关场数）']
    for key, row in result['measures'].items():
        if key in selected:
            value = f'{row["mean"]:.2f}' if row['mean'] is not None else '未知'
            lines.append(f'{row["name"]}\n平均：{value}；有效{row["sample_count"]}局，缺失{row["missing_count"]}局')
    relic = result['relic']
    if relic and 'relic' in selected:
        value, note = rate_text(relic)
        lines.append(f'{relic["name"]} · 归档时持有率：{value}\n{note}')
    return lines + list(LIMITS)


class StatisticsCard(QWidget):
    def __init__(self, result, scope, nickname='', avatar=None, parent=None):
        super().__init__(parent)
        self.setFixedWidth(680)
        self.setObjectName('personalStatisticsCard')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet('''
            #personalStatisticsCard {background:#1e1e20; border-radius:16px;}
            #personalStatisticsCard QLabel {color:#f4f5f7; background:transparent; border:0; font-size:13px;}
            #personalStatisticsCard #cardTitle {font-size:22px; font-weight:bold;}
            #personalStatisticsCard #cardBadge {background:#2b3f42; border-radius:12px; color:#9be3e9; font-size:22px; font-weight:bold;}
            #personalStatisticsCard #cardScope {padding:5px 9px; border-radius:9px; background:#3a3b3e;}
            #personalStatisticsCard #cardMetricName {color:#9be3e9; font-size:13px;}
            #personalStatisticsCard #cardMetricValue {color:white; font-size:24px; font-weight:bold;}
            #personalStatisticsCard #cardRateValue {color:white; font-size:18px; font-weight:bold;}
            #personalStatisticsCard #cardSampleNote {color:#c3c8d0; font-size:11px;}
        ''')
        title = nickname.strip() or TITLE
        self.lines = [title, scope, f'本机归档样本：{result["archive_count"]}局（不是通关场数）']
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(16)
        header = QHBoxLayout()
        badge = self.label('黑流', 'cardBadge')
        badge.setFixedSize(72, 72)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if avatar is not None:
            portrait = portrait_icon('operator', avatar).pixmap(144, 144)
            portrait.setDevicePixelRatio(2)
            badge.setPixmap(portrait)
        header.addWidget(badge)
        titles = QVBoxLayout()
        titles.addWidget(self.label(title, 'cardTitle'))
        capsules = QHBoxLayout()
        for line in scope.split(' · '):
            capsules.addWidget(self.label(line, 'cardScope'))
        capsules.addStretch()
        titles.addLayout(capsules)
        titles.addWidget(self.label(self.lines[2], 'cardSampleNote'))
        header.addLayout(titles, 1)
        layout.addLayout(header)

        metrics = QGridLayout()
        metrics.setHorizontalSpacing(10)
        layout.addLayout(metrics)
        for column, (name, value, unit, count, missing) in enumerate(metric_rows(result)):
            metrics.setColumnStretch(column, 1)
            metrics.addWidget(self.label(name, 'cardMetricName'), 0, column)
            metrics.addWidget(self.label(value, 'cardMetricValue'), 1, column)
            note = f'{unit} · {count} 有效局' if unit else f'{count} 有效局'
            metrics.addWidget(self.label(note, 'cardSampleNote'), 2, column)
            if missing:
                metrics.addWidget(self.label(f'缺失{missing}局', 'cardSampleNote'), 3, column)
            self.lines.append(f'{name}：{value} {note}' + (f' · 缺失{missing}局' if missing else ''))

        rates = ([result['combination']] if result['combination'] else []) + result['attention']
        if rates:
            grid = QGridLayout()
            grid.setHorizontalSpacing(20)
            grid.setVerticalSpacing(14)
            columns = min(3, len(rates))
            for index, row in enumerate(rates):
                column = index % columns
                grid.setColumnStretch(column, 1)
                grid.addLayout(self.rate_block(row), index // columns, column)
            layout.addLayout(grid)
            first = rates[0]
            layout.addWidget(self.label(
                f"持有率只计清单完整的 {first['sample_count']} 局，排除清单不完整 {first['excluded_incomplete_count']} 局。",
                'cardSampleNote'))
        layout.addWidget(self.label(PARTS_NOTE, 'cardSampleNote'))
        source_note = '总估价采用归档前最近的画面实读。'
        if any(result['measures'].get(key, {}).get('sample_count') for key in ('score', 'real_domain')):
            source_note += '结算分和实托邦来自手动记录。'
        layout.addWidget(self.label(source_note, 'cardSampleNote'))
        layout.addWidget(self.label(' '.join(LIMITS), 'cardSampleNote'))
        self.lines.extend((PARTS_NOTE, source_note, *LIMITS))
        self.ensurePolished()
        layout.activate()
        self.setFixedHeight(layout.heightForWidth(self.width()))

    @staticmethod
    def label(text, name):
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setObjectName(name)
        label.setWordWrap(True)
        return label

    def rate_block(self, row):
        block = QVBoxLayout()
        names = ' + '.join(row['names'])
        heading = '组合同时持有率' if len(row['ids']) > 1 else '归档时持有率'
        block.addWidget(self.label(heading, 'cardMetricName'))
        group = QHBoxLayout()
        group.setSpacing(2)
        for identity, name in zip(row['ids'], row['names']):
            artwork = relic_icon(identity)
            if not artwork.isNull():
                picture = QLabel()
                picture.setAccessibleName('统计条目图标：' + name)
                pix = artwork.pixmap(48, 48)
                pix.setDevicePixelRatio(2)
                picture.setPixmap(pix)
                group.addWidget(picture)
        value, note = rate_text(row)
        group.addStretch()
        group.addWidget(self.label(value, 'cardRateValue'))
        block.addLayout(group)
        block.addWidget(self.label(names, 'cardItemName'))
        block.addWidget(self.label(f"持有 {row['held_count']} 局 / {row['sample_count']} 有效局", 'cardSampleNote'))
        block.addStretch()
        self.lines.append(f'{names} · {heading}：{value}\n{note}')
        return block

    def png(self):
        image = QImage(self.size() * 2, QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(2)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        self.render(painter, self.rect().topLeft(),
                    renderFlags=QWidget.RenderFlag.DrawChildren)
        painter.end()
        raw = QByteArray()
        buffer = QBuffer(raw)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buffer, 'PNG'):
            raise ValueError('展示卡图片未能生成，未写入文件。')
        return bytes(raw)


class RelicSelection(QDialog):
    def __init__(self, title, selected, combination, parent):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(440, 520)
        self.combination = combination
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索收藏品名称')
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.choices = QListWidget()
        self.choices.setAccessibleName(title)
        for identity, relic in catalog()['relics'].items():
            item = QListWidgetItem(relic['name'], self.choices)
            item.setData(Qt.ItemDataRole.UserRole, identity)
            item.setCheckState(Qt.CheckState.Checked if identity in selected else Qt.CheckState.Unchecked)
        layout.addWidget(self.choices, 1)
        self.count = QLabel()
        layout.addWidget(self.count)
        self.actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.actions.button(QDialogButtonBox.StandardButton.Ok).setText('确定')
        self.actions.button(QDialogButtonBox.StandardButton.Cancel).setText('取消')
        self.actions.accepted.connect(self.accept)
        self.actions.rejected.connect(self.reject)
        layout.addWidget(self.actions)
        self.search.textChanged.connect(self.filter)
        self.choices.itemChanged.connect(self.update_count)
        self.update_count()

    def selected(self):
        return tuple(item.data(Qt.ItemDataRole.UserRole)
                     for index in range(self.choices.count())
                     if (item := self.choices.item(index)).checkState() == Qt.CheckState.Checked)

    def filter(self, query):
        for index in range(self.choices.count()):
            item = self.choices.item(index)
            item.setHidden(query.strip().casefold() not in item.text().casefold())

    def update_count(self):
        count = len(self.selected())
        self.count.setText(f'已选 {count} 件' + (' · 选 2 至 4 件，取消组合可清空' if self.combination else ''))
        self.actions.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            not self.combination or count in (0, 2, 3, 4))


class CardControls:
    def __init__(self, page, body):
        self.page = page
        self.records = None
        self.detail_selection = None
        self.cohort_scope = ''
        self.card = self.viewer = self.png_data = None
        self.attention = None
        self.combination = ()
        body.removeWidget(page.detail)
        self.pages = QTabWidget()
        self.pages.addTab(page.detail, '数值与适用范围')
        body.insertWidget(body.count() - 1, self.pages, 1)

        widget = QWidget()
        layout = QVBoxLayout(widget)
        identity = QHBoxLayout()
        self.nickname = QLineEdit()
        self.nickname.setAccessibleName('卡片昵称')
        self.nickname.setPlaceholderText('自定义昵称（可留空）')
        self.nickname.setMaxLength(32)
        identity.addWidget(self.nickname, 1)
        self.avatar = QComboBox()
        self.avatar.setAccessibleName('卡片头像')
        self.avatar.addItem('默认徽章', None)
        identity.addWidget(self.avatar, 1)
        layout.addLayout(identity)

        scope = QHBoxLayout()
        self.period = QComboBox()
        self.period.setAccessibleName('归档时间范围')
        for count in (0, 20, 50, 100):
            self.period.addItem('全部已归档' if count == 0 else f'最近 {count} 局', count)
        self.period.setToolTip('先按分队和保密等级筛选，再按本机归档时间取最近记录。')
        scope.addWidget(QLabel('卡片范围'))
        scope.addWidget(self.period, 1)
        layout.addLayout(scope)

        choices = QHBoxLayout()
        self.choose_attention = QPushButton('关注收藏品')
        self.choose_combination = QPushButton('选择藏品组合')
        choices.addWidget(self.choose_attention)
        choices.addWidget(self.choose_combination)
        layout.addLayout(choices)

        actions = QHBoxLayout()
        self.build = QPushButton('生成本机展示卡')
        self.view = QPushButton('放大查看')
        self.save = QPushButton('保存 PNG')
        self.view.setEnabled(False)
        self.save.setEnabled(False)
        for button in (self.build, self.view, self.save):
            actions.addWidget(button)
        layout.addLayout(actions)

        self.status = QLabel('昵称和头像仅用于本机预览，保存后会出现在图片中。')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.preview = ReferenceImage('生成后可预览统计卡')
        self.preview.setAccessibleName('本机统计展示卡缩放预览')
        self.scroll.setWidget(self.preview)
        layout.addWidget(self.scroll, 1)
        self.pages.addTab(widget, '本机展示卡')
        self.pages.currentChanged.connect(self.tab_changed)
        self.nickname.textChanged.connect(self.invalidate)
        self.avatar.currentIndexChanged.connect(self.invalidate)
        self.period.currentIndexChanged.connect(self.invalidate)
        self.choose_attention.clicked.connect(lambda: self.choose(False))
        self.choose_combination.clicked.connect(lambda: self.choose(True))
        self.build.clicked.connect(self.generate)
        self.view.clicked.connect(self.open_viewer)
        self.save.clicked.connect(self.export)

    def tab_changed(self, index):
        self.page.relic.setVisible(index != 1)
        if index != 1 or self.avatar.count() > 1:
            return
        for identity, profile in operator_profiles().items():
            icon = portrait_icon('operator', identity)
            if not icon.isNull():
                self.avatar.addItem(icon, profile['name'], identity)

    def choose(self, combination):
        initial = self.combination if combination else self.effective_attention()
        button = self.choose_combination if combination else self.choose_attention
        title = '藏品组合' if combination else '关注收藏品'
        dialog = RelicSelection(title, initial, combination, self.page)
        if not dialog.exec():
            return
        selected = dialog.selected()
        if selected == initial:
            return
        button.setText(f'{title}（{len(selected)} 件）' if selected else title)
        if combination:
            self.combination = selected
        else:
            self.attention = selected
        self.invalidate()

    def effective_attention(self):
        if self.attention is not None:
            return self.attention
        previous = self.detail_selection
        return (previous,) if previous is not None else ()

    def scope(self):
        return self.period.currentText() + ' · ' + self.cohort_scope

    def scoped_records(self):
        if self.records is None:
            return None
        count = self.period.currentData()
        return self.records[:count] if count else self.records

    def sync(self, records, cohort_scope='', detail_selection=None):
        before = self.scoped_records()
        self.records = records
        self.cohort_scope = cohort_scope
        self.detail_selection = detail_selection
        if self.card is not None and (before != self.scoped_records()
                                      or self.scope() != self.built_scope
                                      or self.effective_attention() != self.built_attention):
            self.invalidate()

    def invalidate(self, *_):
        self.preview.clear()
        self.preview.setAccessibleDescription('')
        if self.viewer is not None:
            self.viewer.close()
            self.viewer.deleteLater()
            self.viewer = None
        if self.card is not None:
            self.card.deleteLater()
        self.card = self.png_data = None
        self.view.setEnabled(False)
        self.save.setEnabled(False)
        self.status.setToolTip('')
        self.status.setText('生成后可预览和保存。昵称与头像会出现在图片中。')

    def generate(self):
        records = self.scoped_records()
        if records is None:
            self.invalidate()
            self.status.setText('本机历史暂不可用，无法生成统计卡。')
            return False
        attention = self.effective_attention()
        result = statistics(records, attention=attention, combination=self.combination,
                            include_manual=self.page.include_manual.isChecked())
        self.invalidate()
        self.built_scope = self.scope()
        self.built_attention = attention
        card = StatisticsCard(result, self.built_scope, self.nickname.text(), self.avatar.currentData(), self.page)
        try:
            raw = card.png()
        except ValueError as error:
            card.deleteLater()
            self.status.setText(str(error))
            return False
        self.card, self.png_data = card, raw
        self.preview.set_data(raw, '展示卡图片暂不可读')
        self.preview.setAccessibleDescription('\n'.join(card.lines))
        self.view.setEnabled(True)
        self.save.setEnabled(True)
        self.status.setText('已在本机生成 2 倍分辨率 PNG，可放大查看或保存。')
        return True

    def open_viewer(self):
        if self.card is None:
            return False
        if self.viewer is None:
            picture = ReferenceImage()
            picture.set_data(self.png_data, '展示卡图片暂不可读')
            picture.setAccessibleDescription('\n'.join(self.card.lines))
            style = '#statisticsCardViewer{background:#1e1e20;border-color:#1e1e20;}'
            self.viewer = ToolPopover('统计展示卡', picture, self.page, theme='dark',
                                      extra_style=style, object_name='statisticsCardViewer')
            area = self.page.screen().availableGeometry()
            self.viewer.resize(min(self.card.width() + 48, area.width()),
                               min(self.card.height() + 96, area.height()))
        self.viewer.show()
        self.viewer.raise_()
        return True

    def export(self):
        card = self.card
        if card is None:
            return False
        name, _ = QFileDialog.getSaveFileName(
            self.page, '保存本机统计展示卡', '黑流树海统计卡.png', 'PNG图片 (*.png)',
            options=QFileDialog.Option.DontConfirmOverwrite)
        if not name:
            return False
        if card is not self.card:
            self.status.setText('统计在选择位置期间发生变化，请重新生成。')
            return False
        target = Path(name)
        overwrite = False
        if target.exists() or target.is_symlink():
            answer = QMessageBox.question(
                self.page, '已有同名图片', '是否用当前展示卡替换所选文件？',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return False
            overwrite = True
        if card is not self.card:
            return False
        try:
            from rouge.ui.player_note_export import publish_bytes
            result = publish_bytes(self.png_data, target, overwrite=overwrite, suffixes=('.png',))
        except (OSError, ValueError) as error:
            from rouge.ui.player_file_messages import file_issue
            self.status.setText('图片未保存：' + file_issue(error))
            return False
        self.status.setText('图片已保存到所选本机位置。' + (result['warning'] or ''))
        return True
