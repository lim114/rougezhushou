"""Manual current-version battle reader, with real category branches."""
from rouge.engine.current_enemy_forecast import _forecasts
from rouge.ui.chrome.reference_style import readable
from rouge.ui.chrome.navigation import navigation
from copy import deepcopy
import msgspec
from PySide6.QtCore import Qt,QSize,QSignalBlocker
from PySide6.QtGui import QPixmap,QIcon
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,QTabWidget,QSplitter,QListWidget,QListWidgetItem,QLineEdit,QCheckBox,QStackedWidget,QScrollArea,QListView,QAbstractItemView,QSizePolicy
from rouge.data_ref import current_battle_reference as model,expansion_reference as version
from rouge.ui.branch_choice import BranchChoice
from rouge.ui.boss_hunt_view import _technical_json
from rouge.ui.reference_copy import mechanism_copy
from rouge.ui.battle_reading import BattleReading
from rouge.ui.enemy_overview import enemy_sections, verified_image
from rouge.ui.web_host.documents import DocumentAction, DocumentCard, DocumentPage, DocumentSection
from rouge.ui.battle_enemy_readers import close_reader, sync_reader, open_reader


class BattleOverview(BattleReading):
    """Navigate by exact keys in the current stage, never by display name."""

    def activate(self, key):
        if key == "map":
            return self.source_reader.open_map_positions()
        if key == "objects":
            return self.source_reader.open_stage_objects()
        if key == "events":
            return self.source_reader.open_event_origins()
        if key == "pair":
            return self.source_reader.open_paired_stage()
        if key == "tomimi":
            return self.source_reader.open_tomimi()
        if key == "prts":
            return self.source_reader.open_prts()
        if key.startswith("enemy:") and self.document.allows(key):
            if model.stage_reference(self.source_reader.stage_id) != self.source_reader.result:
                self.source_reader._clear()
                return False
            if self.source_reader.enemy_choices.select_value(key.removeprefix("enemy:")):
                self.source_reader.tabs.setCurrentIndex(1)
                return True
        return False

    def request(self, key, raw):
        panel = self.source_reader
        if key in ("difficulty", "enemy-relics"):
            try:
                value = msgspec.json.decode(raw, type=(int | None) if key == "difficulty" else bool)
            except msgspec.DecodeError:
                return False
            if key == "difficulty" and value is not None and value not in self.document.payload["grades"]:
                return False
            if model.stage_reference(panel.stage_id) != panel.result:
                panel._clear()
                return False
            if key == "difficulty":
                panel.preview_grade = value
            else:
                panel.preview_enemy_relics = value
            panel._publish_preview(self.document.sections)
            return True
        if key in ("native-enemy", "boss"):
            try:
                enemy = msgspec.json.decode(raw, type=str)
            except msgspec.DecodeError:
                return False
            return panel.open_enemy_detail(enemy, boss=key == "boss")
        return False


class CurrentBattlePanel(QWidget):
    def __init__(self, stage_id, parent=None, *, interactive=False):
        super().__init__(parent)
        self.stage_id = stage_id
        self.result = None
        self.source_identity = None
        self.enemy_key = None
        self.action_key = None
        self.run_config = {}
        self.enemy_forecasts = {}
        self.interactive = interactive
        self.preview_context = {}
        self.preview_content = None
        self.preview_relics = []
        self.preview_grade = None
        self.preview_enemy_relics = True
        self.preview_focus = ""
        self.preview_focus_serial = 0
        self._action_object_names = {}
        self.tomimi_dialog = None
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        header.addWidget(QLabel('作战预览'), 1)
        self.tomimi_button = QPushButton('Tomimi');self.tomimi_button.setToolTip('查看关卡网页');header.addWidget(self.tomimi_button)
        self.tomimi_button.clicked.connect(self.open_tomimi)
        self.details_toggle = QCheckBox('资料说明')
        self.source_toggle = QCheckBox('原始资料')
        self.refresh_button = QPushButton('刷新资料')
        for control in (self.details_toggle, self.source_toggle, self.refresh_button):
            header.addWidget(control)
        layout.addLayout(header)
        self.notice = QLabel(model.NOTICE)
        self.notice.setWordWrap(True)
        self.notice.hide()
        layout.addWidget(self.notice)
        self.reading_stack = QStackedWidget()
        self.reading_stack.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
        self.tabs = QTabWidget()
        self.reading_stack.addWidget(self.tabs)
        self.technical = BattleReading(self, "本关完整原始资料与来源")
        self.reading_stack.addWidget(self.technical)
        layout.addWidget(self.reading_stack, 1)
        self.source_toggle.toggled.connect(lambda checked: self.reading_stack.setCurrentWidget(self.technical if checked else self.tabs))
        self.overview = BattleOverview(self, "地图与关卡")
        self.stage_objects_dialog = None
        self.tabs.addTab(self.overview, "地图与关卡")
        enemies = QWidget()
        body = QVBoxLayout(enemies)
        self.enemy_scroll=QScrollArea();self.enemy_scroll.setWidgetResizable(True);self.enemy_scroll.setFrameShape(QScrollArea.Shape.NoFrame);self.enemy_scroll.setWidget(enemies)
        self.enemy_search=QLineEdit();self.enemy_search.setMaxLength(120);self.enemy_search.setPlaceholderText('搜索敌人或机制');self.enemy_search.setToolTip('按敌人名称或图鉴描述搜索，如隐匿、攻击。')
        search_row=QHBoxLayout();search_row.addWidget(self.enemy_search,1);body.addLayout(search_row)
        self.enemy_search_notice=QLabel('');self.enemy_search_notice.setWordWrap(True);body.addWidget(self.enemy_search_notice)
        self.enemy_combo = QComboBox()
        self.enemy_choices = BranchChoice(self.enemy_combo, [], overview_label='总览（本关候选）', placeholder='总览（按分类查看机制）')
        self.enemy_search.textChanged.connect(self.filter_enemies)
        body.addWidget(self.enemy_choices)
        from rouge.ui.player_catalog_grid import CatalogGrid
        self.enemy_grid_toggle = QPushButton('展开敌人图册')
        self.enemy_grid_toggle.setCheckable(True)
        self.enemy_grid_toggle.setChecked(False)
        search_row.addWidget(self.enemy_grid_toggle)
        self.enemy_grid = CatalogGrid()
        self.enemy_grid.setAccessibleName('本关敌人候选图册；点击图片查看机制')
        self.enemy_grid.set_tile_size(48)
        self.enemy_grid.setMinimumHeight(124)
        self.enemy_grid.setMaximumHeight(132)
        body.addWidget(self.enemy_grid)
        self.enemy_grid.hide()
        self.enemy_grid_toggle.toggled.connect(self._show_enemy_grid)
        self.enemy_grid.currentItemChanged.connect(self._enemy_grid_selected)
        self.enemy_choices.branch.currentIndexChanged.connect(self._sync_enemy_grid)
        self.enemy_portrait = QLabel()
        self.enemy_portrait.setMinimumSize(85, 85)
        self.enemy_portrait.setMaximumSize(96, 96)
        self.enemy_portrait.setWordWrap(True)
        self.enemy_portrait.setAlignment(Qt.AlignmentFlag.AlignCenter)
        related=QHBoxLayout();related.setContentsMargins(0,0,0,0);body.addLayout(related)
        self.hanko_button = QPushButton('汉科与烟雾弹')
        self.hanko_button.hide()
        related.addWidget(self.hanko_button)
        self.hanko_button.clicked.connect(self.open_hanko)
        self.elbert_button = QPushButton('首领与火种')
        self.elbert_button.hide()
        related.addWidget(self.elbert_button)
        self.elbert_button.clicked.connect(self.open_elbert)
        self.shop_vault_dialog = None
        self.shop_vault_button = QPushButton('坎诺特与保险柜')
        self.shop_vault_button.hide()
        self.shop_vault_button.setEnabled(False)
        related.addWidget(self.shop_vault_button)
        self.shop_vault_button.clicked.connect(self.open_shop_vault)
        self.sun_boss_button = QPushButton('首领与祭台')
        self.sun_boss_button.hide()
        related.addWidget(self.sun_boss_button)
        self.sun_boss_button.clicked.connect(self.open_sun_boss)
        self.boss_documents_button = QPushButton('首领机制')
        self.boss_documents_button.hide()
        related.addWidget(self.boss_documents_button)
        self.boss_documents_button.clicked.connect(self.open_boss_documents)
        self.enemy_spawns_dialog = None
        self.enemy_spawns_button = QPushButton('出怪与位置')
        self.enemy_spawns_button.hide()
        related.addWidget(self.enemy_spawns_button)
        self.enemy_spawns_button.clicked.connect(self.open_enemy_spawns)
        self.guest_knights_button = QPushButton('双骑士机制')
        self.guest_knights_button.hide()
        related.addWidget(self.guest_knights_button)
        self.guest_knights_button.clicked.connect(self.open_guest_knights)
        self.guest_crystals_button = QPushButton('双晶兽机制')
        self.guest_crystals_button.hide()
        related.addWidget(self.guest_crystals_button)
        self.guest_crystals_button.clicked.connect(self.open_guest_crystals)
        self.guest_material_button = QPushButton('物欲拮抗者机制')
        self.guest_material_button.hide()
        related.addWidget(self.guest_material_button)
        self.guest_material_button.clicked.connect(self.open_guest_material)
        related.addStretch(1)
        self.enemy_player = BattleReading(self, "敌人机制")
        self.enemy_topics = QComboBox()
        self.enemy_topics.setAccessibleName("跳转到敌人资料分组")
        self.enemy_topics.addItem("总览", "")
        self.enemy_topics.currentIndexChanged.connect(self._focus_enemy_topic)
        enemy_detail = QHBoxLayout()
        enemy_detail.addWidget(self.enemy_portrait, 0, Qt.AlignmentFlag.AlignTop)
        reading = QVBoxLayout()
        reading.addWidget(self.enemy_topics)
        reading.addWidget(self.enemy_player, 1)
        enemy_detail.addLayout(reading, 1)
        self.enemy_details = QWidget()
        self.enemy_details.setLayout(enemy_detail)
        self.enemy_overview = BattleOverview(self, "本关敌人候选")
        self.enemy_reading_stack=QStackedWidget();self.enemy_reading_stack.addWidget(self.enemy_overview);self.enemy_reading_stack.addWidget(self.enemy_details)
        self.enemy_reading_stack.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
        # Keep room for the web search field and body in a short dialog.
        self.enemy_reading_stack.setMinimumHeight(self.enemy_topics.sizeHint().height() + 210)
        body.addWidget(self.enemy_reading_stack,1)
        self.tabs.addTab(self.enemy_scroll, '敌人和机制')
        wave = QWidget()
        self.wave_scroll=QScrollArea();self.wave_scroll.setWidgetResizable(True);self.wave_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QVBoxLayout(wave)
        self.wave_scroll.setWidget(wave)
        self.queue_kind = QComboBox()
        self.queue_kind.addItem('总览（全部条目）', None)
        self.queue_kind.addItem('主波次', 'main')
        self.queue_kind.addItem('条件分支', 'branch')
        filters=QHBoxLayout();filters.addWidget(self.queue_kind);self.action_group=QComboBox();self.action_group.addItem('全部分组',None);filters.addWidget(self.action_group)
        self.action_focus=QComboBox();self.action_focus.addItem('全部资料条目',None)
        for key,label in(('enemy','所选敌人'),('hidden','隐藏组'),('random','随机组'),('predefined','装置与预置单位')):self.action_focus.addItem(label,key)
        filters.addWidget(self.action_focus);body.addLayout(filters)
        self.action_filter_notice=QLabel();self.action_filter_notice.setWordWrap(True);body.addWidget(self.action_filter_notice)
        split = self.action_split = QSplitter()
        split.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
        self._action_sizes = {}
        self.actions = QListWidget()
        self.actions.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
        self.actions.setAccessibleName('出怪与条件条目；配置数量与等待参数')
        self.actions.setToolTip('数量和等待来自关卡配置。双击条目或按回车查看对应地图位置。')
        self.actions.setIconSize(QSize(40,40));self.actions.setWordWrap(True)
        self.actions.setResizeMode(QListView.ResizeMode.Adjust)
        self.actions.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.actions.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        from rouge.ui.wrapped_item_delegate import WrappedItemDelegate
        self.actions.setItemDelegate(WrappedItemDelegate(self.actions,(0,)))
        split.addWidget(self.actions)
        self.action_player = BattleReading(self, "出怪与条件")
        self.action_player.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
        split.addWidget(self.action_player)
        split.setSizes([350, 650])
        body.addWidget(split, 1)
        links=QHBoxLayout();body.addLayout(links)
        self.action_position_button = QPushButton('地图位置')
        links.addWidget(self.action_position_button)
        self.action_position_button.clicked.connect(self.open_action_positions)
        self.actions.itemActivated.connect(lambda _item:self.action_position_button.click())
        self.tabs.addTab(self.wave_scroll, '出怪与条件')
        self.spawn_candidates_button = QPushButton('候选与分组')
        links.addWidget(self.spawn_candidates_button)
        self.spawn_candidates_button.clicked.connect(self.open_spawn_candidates)
        self.route_itinerary_dialog = None
        self.route_itinerary_button = QPushButton('行程与停留')
        links.addWidget(self.route_itinerary_button)
        self.route_itinerary_button.clicked.connect(self.open_route_itinerary)
        from rouge.ui.current_settlement_modes_view import CurrentSettlementModesPanel
        self.settlement = CurrentSettlementModesPanel(stage_id, load=False)
        from rouge.ui.current_reward_view import CurrentRewardPanel
        self.rewards = CurrentRewardPanel(stage_id, load=False, settlement=self.settlement)
        self.tabs.addTab(self.rewards, '奖励与条件')
        self.rewards.actionSelected.connect(self._reward_action_selected)
        self.details_toggle.toggled.connect(self._show_details)
        self.refresh_button.clicked.connect(self.refresh_reference)
        self.enemy_combo.currentIndexChanged.connect(self._enemy_changed)
        self.queue_kind.currentIndexChanged.connect(self._actions_changed)
        self.action_group.currentIndexChanged.connect(self._actions_changed);self.action_focus.currentIndexChanged.connect(self._actions_changed)
        self.actions.currentItemChanged.connect(self._action_changed)
        self.refresh_reference()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        split=self.action_split
        orientation=Qt.Orientation.Vertical if event.size().width()<self.fontMetrics().horizontalAdvance('界')*56 else Qt.Orientation.Horizontal
        if split.orientation()!=orientation:
            self._action_sizes[split.orientation()]=split.sizes()
            split.setOrientation(orientation)
            split.setSizes(self._action_sizes.get(orientation,[2,3]))

    def _show_details(self, checked):
        for label in (self.notice, self.rewards.notice, self.settlement.notice):
            label.setVisible(checked)
        self._enemy_changed(preserve=True, update_actions=False)
        self._action_changed(self.actions.currentItem(),preserve=True)

    def _clear(self):
        self.map_asset = self.stage_summary = ""
        self._enemy_images = {}
        self.has_origins = False
        self._close_tomimi();self.tomimi_button.hide();self.tomimi_button.setEnabled(False)
        self._close_guest_material()
        self.guest_material_button.hide()
        self.guest_material_button.setEnabled(False)
        self._close_guest_crystals()
        self.guest_crystals_button.hide()
        self.guest_crystals_button.setEnabled(False)
        self._close_guest_knights()
        self.guest_knights_button.hide()
        self.guest_knights_button.setEnabled(False)
        self._close_route_itinerary()
        self.route_itinerary_button.setEnabled(False)
        self._close_stage_objects()

        self._close_enemy_spawns()
        self.enemy_spawns_button.hide()
        self.enemy_spawns_button.setEnabled(False)
        self._close_boss_documents()
        self.boss_documents_button.hide()
        self.boss_documents_button.setEnabled(False)
        self._close_sun_boss()
        self.sun_boss_button.hide()
        self.sun_boss_button.setEnabled(False)
        self._close_shop_vault()
        self.shop_vault_button.hide()
        self.shop_vault_button.setEnabled(False)
        self._close_elbert()
        self.elbert_button.hide()
        self.elbert_button.setEnabled(False)
        self._close_hanko()
        self.hanko_button.hide()
        self.hanko_button.setEnabled(False)
        self._close_spawn_candidates()
        self.spawn_candidates_button.setEnabled(False)
        self._close_event_origins()


        self._close_map_positions()

        self.action_position_button.setEnabled(False)
        self.result = None
        self.enemy_forecasts = {}
        self.preview_content = None
        self.preview_grade = None
        self.preview_focus = ""
        self.source_identity = None
        self.enemy_key = None
        self.action_key = None
        self._enemy_icons = {}
        self._action_object_names = {}


        self.enemy_portrait.clear()
        self.enemy_search_notice.setText('暂无关卡资料。');self.enemy_search_notice.show()
        self.enemy_choices.set_groups([], emit=False)
        self._sync_enemy_grid()
        self.enemy_reading_stack.setCurrentWidget(self.enemy_details)
        blocked = self.actions.blockSignals(True)
        self.actions.clear()
        self.action_filter_notice.setText('暂无出怪资料。')
        group_blocked=self.action_group.blockSignals(True);self.action_group.clear();self.action_group.addItem('全部分组',None);self.action_group.blockSignals(group_blocked)
        self.actions.blockSignals(blocked)
        self.details_toggle.setChecked(False)
        for reader in (self.overview, self.enemy_overview, self.enemy_player, self.action_player, self.technical):
            reader.clear()
        self.rewards.clear_reference()
        self.settlement.clear_reference()
        self.source_toggle.setChecked(False)
        with QSignalBlocker(self.enemy_topics):
            self.enemy_topics.clear();self.enemy_topics.addItem('总览',None)
        self.rewards.sections.setCurrentIndex(0)

    def refresh_reference(self):
        if self.interactive:
            packet = model.packet()
            fresh = model.stage_reference(self.stage_id, prepared_packet=packet)
        else:
            fresh = model.stage_reference(self.stage_id)
        if fresh is None:
            self._clear()
            return False
        keep = self.result is not None
        if keep and not (self.source_identity == fresh['source_identity'] and (self.result['id'] == fresh['id'])):
            self._clear()
            return False
        if not keep:
            self._close_tomimi()
            self._close_event_origins()
            self._close_spawn_candidates()
        old_enemy = self.enemy_combo.currentData() if keep else None
        self.result = fresh
        from rouge.data_ref.current_stage_objects import from_battle as object_reference
        objects=object_reference(fresh)
        self._action_object_names={r['source_selector']:r['name']for r in objects['entries']}if objects is not None and objects['battle_source_identity']==fresh['source_identity']else{}
        self.source_identity = fresh['source_identity']
        from rouge.data_ref.tomimi_reference import target
        has_tomimi = target(fresh) is not None
        self.tomimi_button.setVisible(has_tomimi and not self.interactive)
        self.tomimi_button.setEnabled(has_tomimi)
        from rouge.data_ref.enemy_portrait_supplement import portrait
        self._enemy_icons = {}
        self._enemy_images = {}
        for enemy in fresh["enemies"]:
            raw = model.picture_for_enemy(enemy)
            picture = QPixmap()
            icon = QIcon()
            if raw and picture.loadFromData(raw, "PNG"):
                icon = QIcon(picture)
                info = enemy["portrait"] if enemy.get("portrait") is not None else portrait(enemy)
                self._enemy_images[enemy["key"]] = verified_image(info)
            self._enemy_icons[enemy["key"]] = icon
        if not keep:
            from rouge.engine.current_enemy_environment import stage_environment_reference
            self.enemy_forecasts = _forecasts(fresh, self.run_config, stage_environment_reference)
        from rouge.data_ref.current_event_battles import stage_has_reference
        self.has_origins = stage_has_reference(self.stage_id)
        origin = getattr(self, 'event_origins_dialog', None)
        if keep and origin is not None and origin.isVisible():
            origin.panel.refresh_reference()

        self.spawn_candidates_button.setEnabled(True)
        self.settlement.refresh_reference()
        self.technical.render(_technical_json(fresh), preserve=keep)
        raw = version.image_bytes(fresh["image"])
        self.map_asset = verified_image(fresh["image"]) if raw and QPixmap().loadFromData(raw, "PNG") else ""
        self.stage_summary = model.summary_text(fresh)
        if self.interactive and self.preview_content is None:
            from rouge.ui.battle_preview_document import stage_content
            self.preview_content = stage_content(fresh, packet, objects)
        if not keep:
            tiers = ["tier-" + key for key in model.TIERS]
            self.overview.reading = dict(query="", scroll=0, expanded=["map", *tiers])
            self.enemy_overview.reading = dict(query="", scroll=0, expanded=tiers)
        self.install_enemy_choices(old_enemy)
        self._enemy_changed(preserve=keep, update_actions=False)
        if not keep:
            blocked=self.action_group.blockSignals(True);self.action_group.setCurrentIndex(0);self.action_group.blockSignals(blocked)
        self._actions_changed(preserve=keep)
        if not keep:
            self.tabs.setCurrentIndex(0)

            self.source_toggle.setChecked(False)
            self.details_toggle.setChecked(False)
            self.rewards.sections.setCurrentIndex(0)
        self.rewards.refresh_reference()
        for name in ('position_dialog', 'action_position_dialog', 'spawn_candidates_dialog'):
            dialog = getattr(self, name, None)
            if dialog is not None and dialog.isVisible():
                dialog.panel.refresh_reference()
        self._sync_stage_objects(keep)
        self._sync_route_itinerary(keep)
        return True

    def set_context(self,config, *, relics=None):
        changed_relics = relics is not None and relics != self.preview_relics
        if changed_relics:
            self.preview_relics = relics
        conditions={key:deepcopy(config[key])for key in('difficulty','zone')if key in config}
        previous_preview = self.preview_context
        self.preview_context = {key: {field: value for field, value in config[key].items()
                                     if field in ('id', 'name', 'value', 'mode', 'modeDifficulty')}
                                for key in ('difficulty', 'zone', 'squad') if config.get(key)}
        # Observation time is provenance, not an enemy attribute. Keep the
        # latest provenance without rebuilding lists on an unchanged re-read.
        previous={key:({k:v for k,v in record.items()if k!='captured_at'}if isinstance(record,dict)else record)for key,record in self.run_config.items()}
        current={key:({k:v for k,v in record.items()if k!='captured_at'}if isinstance(record,dict)else record)for key,record in conditions.items()}
        self.run_config=conditions
        if current != previous:
            from rouge.engine.current_enemy_forecast import forecasts
            self.enemy_forecasts=forecasts(self.result,conditions)
            self._sync_enemy_grid()
            self._enemy_changed(preserve=True,update_actions=False)
        elif self.preview_content is not None and (previous_preview != self.preview_context or changed_relics):
            self._publish_preview(self.overview.document.sections)

    def set_run_context(self, state):
        """Update the displayed run snapshot without changing the run or simulation grade."""
        if self.preview_content is None:
            self.set_context(state.get('config', {}))
            return
        from rouge.ui.battle_preview_document import run_summary
        relics = run_summary(state, self.preview_content["relic_catalog"])
        self.set_context(state.get('config', {}), relics=relics)

    def open_paired_stage(self):
        from rouge.ui.player_reference_window import ReferenceWindow, ToolPage
        host = self.window()
        pair = self.preview_content["pair"] if self.preview_content is not None else None
        if pair is None or not isinstance(host, ReferenceWindow):
            return False
        if model.stage_reference(self.stage_id) != self.result:
            self._clear()
            return False
        source = self
        while not isinstance(source, ToolPage):
            source = source.parentWidget()
        original = source.source_parent
        owner = host.parentWidget()
        if getattr(getattr(original, 'panel', None), 'stage_id', None) == pair:
            return owner.present(original)

        def context():
            return (self.result["source_identity"], self.stage_id, pair) if self.result else None

        def sync(panel):
            panel.set_context({**self.run_config, "squad": self.preview_context.get("squad")},
                              relics=self.preview_relics)
            return True

        return host.open_reference(self, ("battle-pair", pair), context,
            lambda page_owner: make_battle_reader(pair, self, historical=True, page_owner=page_owner),
            verify=sync)

    def open_prts(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        if model.stage_reference(self.stage_id) != self.result:
            self._clear()
            return False
        url = self.preview_content["prts"] if self.preview_content is not None else None
        return QDesktopServices.openUrl(QUrl(url)) if url else False

    def focus_enemy(self, key):
        """Locate an exact stage-local enemy reference from the avatar strip."""
        if self.result is None or not any(enemy["key"] == key for enemy in self.result["enemies"]):
            return False
        if self.preview_content is None:
            return self.open_enemy_detail(key)
        self.enemy_search.clear()
        self.enemy_choices.select_value(key)
        self.preview_focus = key
        self.preview_focus_serial += 1
        self.source_toggle.setChecked(False)
        self.tabs.setCurrentIndex(0)
        self._publish_preview(self.overview.document.sections)
        return True

    def open_enemy_detail(self, key, *, boss=False):
        if model.stage_reference(self.stage_id) != self.result or self.result is None:
            self._clear()
            return False
        self.enemy_search.clear()
        if not self.enemy_choices.select_value(key):
            return False
        if boss:
            for name in ('boss_documents', 'hanko', 'elbert', 'sun_boss', 'guest_knights',
                         'guest_crystals', 'guest_material', 'shop_vault'):
                if getattr(self, name + '_button').isEnabled():
                    return getattr(self, 'open_' + name)()
        self.source_toggle.setChecked(False)
        self.tabs.setCurrentIndex(1)
        return True

    def _close_spawn_candidates(self):
        dialog=getattr(self,'spawn_candidates_dialog',None)
        if dialog is not None:dialog.close()

    def _spawn_source_invalidated(self):
        dialog=getattr(self,'spawn_candidates_position_dialog',None)
        if dialog is not None:dialog.panel.clear_reference();dialog.close()
        self.spawn_candidates_position_dialog=None

    def _spawn_action_selected(self,key,*,reader=None):
        if reader is None:
            dialog=getattr(self,'spawn_candidates_dialog',None)
            reader=dialog.panel if dialog is not None else None
        if self.result is None or reader is None or reader.result is None:return False
        if reader.result['battle_source_identity']!=self.result['source_identity']:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        action=next((a for a in self.result['actions']if a['key']==key),None)
        if action is None:return False
        return self.focus_action(action)

    def _spawn_position_requested(self,key):
        okay=self._spawn_action_selected(key) and self.open_action_positions()
        if okay:self.spawn_candidates_position_dialog=self.action_position_dialog
        return okay

    def open_spawn_candidates(self):
        if self.result is None:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.ui.battle_tool_readers import open_tool
        opened=open_tool(self,'spawn_candidates')
        if opened is not None:return opened
        from rouge.ui.current_spawn_candidates_view import CurrentSpawnCandidatesDialog
        self._close_spawn_candidates();self.spawn_candidates_dialog=CurrentSpawnCandidatesDialog(self.stage_id,parent=self)
        panel=self.spawn_candidates_dialog.panel
        if panel.result is None:self._close_spawn_candidates();return False
        panel.actionSelected.connect(self._spawn_action_selected)
        panel.actionPositionRequested.connect(self._spawn_position_requested)
        panel.sourceInvalidated.connect(self._spawn_source_invalidated)
        self.spawn_candidates_dialog.show();return True

    def _reward_action_selected(self,key):
        if self.result is None or self.rewards.result is None or self.result['source_identity']!=self.rewards.result['battle_source_identity']:return False
        action=next((a for a in self.result['actions']if a['key']==key),None)
        if action is None:return False
        return self.focus_action(action)

    def install_enemy_choices(self,preferred=None):
        from rouge.ui.player_enemy_search import matches_normalized
        query = self.enemy_search.text().strip().casefold()
        by_tier = {tier: [] for tier in (*model.TIERS, None)}
        count = 0
        for enemy in (self.result or {}).get('enemies', []):
            if not matches_normalized(enemy, query):
                continue
            count += 1
            by_tier[enemy['tier']].append((enemy['name']+' · 引用资料'+str(enemy['reference_index']+1),
                                         enemy['key'], self._enemy_icons[enemy['key']]))
        groups = [(model.TIERS.get(tier, '类别未确认'), items) for tier, items in by_tier.items()]
        self.enemy_choices.keep_empty_groups = bool(query)
        blocked=self.enemy_combo.blockSignals(True);self.enemy_choices.set_groups(groups,emit=False)
        if preferred is not None:self.enemy_choices.select_value(preferred,emit=False)
        self.enemy_combo.blockSignals(blocked)
        self._sync_enemy_grid()
        self.enemy_search_notice.setText(f'找到{count}条敌人资料。' if query else '可搜索敌人名称或图鉴描述。')
        self.enemy_search_notice.setVisible(bool(query))

    def _show_enemy_grid(self, checked):
        self.enemy_grid.setVisible(checked)
        self.enemy_grid_toggle.setText('收起敌人图册' if checked else '展开敌人图册')

    def _sync_enemy_grid(self, *_):
        key = self.enemy_combo.currentData()
        offset = self.enemy_grid.verticalScrollBar().value()
        names = {e['key']: e['name'] for e in (self.result or {}).get('enemies', [])}
        blocked = self.enemy_grid.blockSignals(True)
        self.enemy_grid.clear()
        # Reuse the already verified branch icons, without rereading images or
        # converting candidate references into actual spawn counts.
        for title, identity, icon in self.enemy_choices.entries():
            item = QListWidgetItem(icon, names[identity])
            item.setData(Qt.ItemDataRole.UserRole, identity)
            item.setToolTip(title + '；候选资料，不是实际出怪数量')
            self.enemy_grid.addItem(item)
            if identity == key:
                self.enemy_grid.setCurrentItem(item)
        self.enemy_grid.verticalScrollBar().setValue(offset)
        self.enemy_grid.blockSignals(blocked)
        self.enemy_grid._selected(self.enemy_grid.currentItem())
        if self.result is None:
            return
        groups = enemy_sections(self.result["enemies"], self.enemy_choices.entries(),
                                self.enemy_forecasts, self._enemy_images, model.TIERS)
        count = f"敌人候选 {self.enemy_grid.count()} / {len(self.result['enemies'])}"
        notice = DocumentSection("count", count, (DocumentCard("", "候选条目不代表实际出场数量。完整面板待补齐本局修正。"),))
        self.enemy_overview.publish(DocumentPage(count, (notice, *groups)))
        buttons = [DocumentAction("map", "查看格子与原图对照"), DocumentAction("objects", "物件与机关")]
        if self.has_origins:
            buttons.append(DocumentAction("events", "关联事件选项"))
        overview = (
            DocumentSection("map", "固定地图", (DocumentCard("",
                "" if self.map_asset else "本关固定原图无法核对，不借用同名关卡图片。",
                self.map_asset, tuple(buttons)),), True),
            DocumentSection("stage", "关卡说明与机关", (DocumentCard("", self.stage_summary),), True),
            notice,
        )
        self._publish_preview(overview + groups)

    def _publish_preview(self, sections):
        if self.preview_content is None:
            self.overview.publish(DocumentPage(self.result["name"], sections))
            return
        from rouge.ui.battle_preview_document import document_payload
        payload = document_payload(self, self.preview_content, self.preview_focus, self.preview_focus_serial)
        actions = (
            DocumentAction("pair", "切换作战类型", enabled=bool(payload["pair"])),
            DocumentAction("tomimi", "Tomimi", enabled=payload["tomimi"]),
            DocumentAction("prts", "PRTS", enabled=bool(payload["prts"])),
        )
        self.overview.publish(DocumentPage(self.result["name"], sections, actions,
                                           interaction="battle", payload=payload))

    def _enemy_grid_selected(self, item, *_):
        if item is not None:
            self.enemy_choices.select_value(item.data(Qt.ItemDataRole.UserRole))

    def _select_enemy_tile(self, key):
        current = self.enemy_grid.currentItem()
        if current is not None and current.data(Qt.ItemDataRole.UserRole) == key:
            return
        item = next((self.enemy_grid.item(i) for i in range(self.enemy_grid.count())
                     if self.enemy_grid.item(i).data(Qt.ItemDataRole.UserRole) == key), None)
        blocked = self.enemy_grid.blockSignals(True)
        self.enemy_grid.setCurrentItem(item)
        self.enemy_grid.blockSignals(blocked)
        self.enemy_grid._selected(item)
        if item is not None:
            self.enemy_grid.scrollToItem(item)

    def filter_enemies(self,*_):
        preferred=self.enemy_combo.currentData();self.install_enemy_choices(preferred);self._enemy_changed(preserve=True)

    def _enemy_changed(self, *_, preserve=False, update_actions=True):
        key = self.enemy_combo.currentData()
        enemy = next((e for e in self.result['enemies'] if e['key'] == key), None) if self.result else None
        keep = preserve and key == self.enemy_key
        self.enemy_key = key
        self._select_enemy_tile(key)
        self.enemy_portrait.setVisible(enemy is not None)
        text = model.enemy_text(enemy, self.enemy_forecasts.get(key)) if enemy else '请选择敌人或关联实体。'
        if not self.details_toggle.isChecked():
            text, _ = mechanism_copy(text, model.NOTICE, extra_detail_headings=('【适用提醒】',))
        topic=self.enemy_topics.currentText()if keep else'总览'
        with QSignalBlocker(self.enemy_topics):
            self.enemy_topics.clear()
            self.enemy_topics.addItem("总览", "")
            for heading in text.splitlines():
                if heading.startswith("【") and heading.endswith("】"):
                    self.enemy_topics.addItem(heading[1:-1], heading)
            self.enemy_topics.setCurrentIndex(max(0, self.enemy_topics.findText(topic)))
        if self.result is not None:
            self.enemy_player.render(text, preserve=keep, focus=self.enemy_topics.currentData())
        self.enemy_reading_stack.setCurrentWidget(self.enemy_details if enemy is not None or self.result is None else self.enemy_overview)
        self.enemy_portrait.clear()
        pix = QPixmap()
        raw = model.picture_for_enemy(enemy)
        if raw and pix.loadFromData(raw, 'PNG'):
            self.enemy_portrait.setPixmap(pix.scaled(90, 90, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        else:
            self.enemy_portrait.setText('暂无图片' if enemy else '')
        self._sync_boss_documents(keep)
        if update_actions and self.action_focus.currentData()=='enemy':self._actions_changed(preserve=True)
        self._sync_sun_boss(keep)
        self._sync_elbert(keep)
        self._sync_hanko(keep)
        self._sync_shop_vault(keep)
        self._sync_enemy_spawns(keep)
        self._sync_guest_knights(keep)
        self._sync_guest_crystals(keep)
        self._sync_guest_material(keep)

    def _focus_enemy_topic(self):
        if self.enemy_player.document is not None:
            text = self.enemy_player.document.sections[0].cards[0].text
            self.enemy_player.render(text, preserve=False, focus=self.enemy_topics.currentData() or "")

    def _actions_changed(self,*_,preserve=False):
        from rouge.ui.player_spawn_filters import action_rows,group_key,group_label,record_text
        old=self.actions.currentItem();key=old.data(Qt.ItemDataRole.UserRole)if old and preserve else None
        kind=self.queue_kind.currentData();actions=self.result['actions']if self.result else[]
        selected_group=None if self.sender()is self.queue_kind else self.action_group.currentData()
        kind_rows=action_rows(actions,kind)
        groups=list(dict.fromkeys(group for a in kind_rows if (group:=group_key(a))is not None))
        blocked=self.action_group.blockSignals(True);self.action_group.clear();self.action_group.addItem('全部分组',None)
        for group in groups:self.action_group.addItem(group_label(group),group)
        index=self.action_group.findData(selected_group)
        if selected_group is not None and index<0:self.action_group.addItem('原分组在当前范围无资料',selected_group);index=self.action_group.count()-1
        self.action_group.setCurrentIndex(max(0,index));self.action_group.blockSignals(blocked)
        rows=action_rows(kind_rows,None,self.action_group.currentData(),self.action_focus.currentData(),self.enemy_key)
        offset=self.actions.verticalScrollBar().value()if preserve else 0
        blocked=self.actions.blockSignals(True);self.actions.clear()
        for action in rows:
            item=QListWidgetItem(record_text(action,self._action_object_names));item.setData(Qt.ItemDataRole.UserRole,action['key'])
            candidates=action['enemy_candidates']
            if len(candidates)==1:item.setIcon(self._enemy_icons[candidates[0]['key']])
            item.setToolTip(item.text()+'；'+('多个引用候选，不任选其中一个头像。'if len(candidates)>1 else'固定资料条目，不证明实际出现或数量。'))
            self.actions.addItem(item)
            if key==action['key']:self.actions.setCurrentItem(item)
        self.actions.blockSignals(blocked)
        if not any(a['key']==key for a in rows):self.actions.setCurrentRow(-1)
        self._action_changed(self.actions.currentItem(),preserve=preserve)
        self.actions.doItemsLayout();self.actions.verticalScrollBar().setValue(offset)
        self.action_filter_notice.setText('请先选择敌人。'if self.action_focus.currentData()=='enemy'and self.enemy_key is None else f'出怪资料 {len(rows)} / {len(actions)}')

    def focus_action(self,action):
        if self.result is None or action not in self.result['actions']:return False
        for widget in(self.action_group,self.action_focus):
            blocked=widget.blockSignals(True);widget.setCurrentIndex(0);widget.blockSignals(blocked)
        blocked=self.queue_kind.blockSignals(True);self.queue_kind.setCurrentIndex(self.queue_kind.findData(action['queue']['kind']));self.queue_kind.blockSignals(blocked);self._actions_changed()
        for i in range(self.actions.count()):
            if self.actions.item(i).data(Qt.ItemDataRole.UserRole)==action['key']:
                self.actions.setCurrentRow(i);self.source_toggle.setChecked(False);self.tabs.setCurrentIndex(2);return True
        return False

    def _action_changed(self,item,*_,preserve=False):
        key=item.data(Qt.ItemDataRole.UserRole)if item else None
        action=next((a for a in self.result['actions']if a['key']==key),None)if self.result else None
        if key!=self.action_key:
            dialog=getattr(self,'action_position_dialog',None)
            if dialog is not None:dialog.close()
        keep=preserve and key==self.action_key;self.action_key=key
        text=model.action_text(action)if action else'请选择一条出怪、装置或条件分支资料。'
        if not self.details_toggle.isChecked():
            text,_=mechanism_copy(text,model.NOTICE)
            if action is not None:
                text=item.text().splitlines()[0]+'\n'+text.partition('\n')[2]
                count=model.number(action['raw'].get('count'))
                text=text.replace('同条目配置数量：'+count+'（可能是候选，不能直接累计）','本条配置数量：'+count)
        if self.result is not None:
            self.action_player.render(text, preserve=keep)
        self.action_position_button.setEnabled(action is not None and action['raw'].get('actionType')in('SPAWN','ACTIVATE_PREDEFINED'))

    def _close_map_positions(self):
        for name in ('position_dialog','action_position_dialog'):
            dialog=getattr(self,name,None)
            if dialog is not None:dialog.close()

    def open_action_positions(self):
        if self.result is None or self.action_key is None:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.ui.battle_tool_readers import open_position
        opened=open_position(self,'action',(self.stage_id,self.action_key),context=lambda:None if self.result is None else(self.result['source_identity'],self.stage_id,self.action_key))
        if opened is not None:return opened
        from rouge.ui.current_action_positions_view import CurrentActionPositionsDialog
        dialog=getattr(self,'action_position_dialog',None)
        self.enemy_spawns_position_dialog=None
        self.spawn_candidates_position_dialog=None
        if dialog is None:self.action_position_dialog=CurrentActionPositionsDialog(self.stage_id,self.action_key,self)
        else:dialog.panel.set_reference(self.stage_id,self.action_key)
        self.action_position_dialog.show();return True

    def open_map_positions(self):
        if self.result is None:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.ui.battle_tool_readers import open_position
        opened=open_position(self,'map',(self.stage_id,),context=lambda:None if self.result is None else(self.result['source_identity'],self.stage_id))
        if opened is not None:return opened
        from rouge.ui.current_map_position_view import CurrentMapPositionDialog
        self._close_map_positions()
        dialog=getattr(self,'position_dialog',None)
        if dialog is None:self.position_dialog=CurrentMapPositionDialog(self.stage_id,self)
        else:dialog.panel.refresh_reference()
        self.position_dialog.show();return True

    def _close_hanko(self):
        close_reader(self,'hanko')

    def _sync_hanko(self,keep):
        sync_reader(self,'hanko',keep)

    def open_hanko(self):
        return open_reader(self,'hanko')

    def _close_elbert(self):
        close_reader(self,'elbert')

    def _sync_elbert(self,keep):
        sync_reader(self,'elbert',keep)

    def open_elbert(self):
        return open_reader(self,'elbert')

    def _close_sun_boss(self):
        close_reader(self,'sun_boss')

    def _sync_sun_boss(self,keep):
        sync_reader(self,'sun_boss',keep)

    def open_sun_boss(self):
        return open_reader(self,'sun_boss')

    def _boss_documents_enemy_requested(self,key,*,reader=None):
        if type(key)is not str or self.result is None:return False
        if reader is None:
            dialog=getattr(self,'boss_documents_dialog',None)
            if dialog is None or not dialog.isVisible():return False
            child=dialog.panel
        else:
            child=reader
            if not child.isVisible():return False
        if child.result is None or child.stage_id!=self.stage_id or child.result.get('stage_id')!=self.stage_id:
            self._close_boss_documents();return False
        if child.result.get('battle_source_identity')!=self.result['source_identity']:
            self._close_boss_documents();return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.data_ref import current_boss_documents as reader
        request=reader.resolve_entity(child.result,child.selected_key,child.related.currentData())
        if request is None or request['stage_id']!=self.stage_id or request['enemy_key']!=key:
            self._close_boss_documents();return False
        if not any(row['key']==key for row in self.result['enemies']):self._close_boss_documents();return False
        if self.enemy_combo.findData(key)<0:self.enemy_search.clear()
        selected=self.enemy_choices.select_value(key)
        if selected:
            self._close_boss_documents();self.source_toggle.setChecked(False);self.tabs.setCurrentIndex(1)
        return selected

    def _close_boss_documents(self):
        close_reader(self,'boss_documents')

    def _sync_boss_documents(self,keep):
        sync_reader(self,'boss_documents',keep)

    def open_boss_documents(self):
        return open_reader(self,'boss_documents')

    def _close_guest_knights(self):
        close_reader(self,'guest_knights')

    def _sync_guest_knights(self,keep):
        sync_reader(self,'guest_knights',keep)

    def open_guest_knights(self):
        return open_reader(self,'guest_knights')

    def _close_guest_crystals(self):
        close_reader(self,'guest_crystals')

    def _sync_guest_crystals(self,keep):
        sync_reader(self,'guest_crystals',keep)

    def open_guest_crystals(self):
        return open_reader(self,'guest_crystals')

    def _close_guest_material(self):
        close_reader(self,'guest_material')

    def _sync_guest_material(self,keep):
        sync_reader(self,'guest_material',keep)

    def open_guest_material(self):
        return open_reader(self,'guest_material')

    def _close_event_origins(self):
        dialog=getattr(self,'event_origins_dialog',None)
        if dialog is not None:dialog.close()

    def open_event_origins(self):
        if self.result is None:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.data_ref.current_event_battles import stage_has_reference
        if not stage_has_reference(self.stage_id):
            self._close_event_origins()
            self.has_origins = False
            self._sync_enemy_grid()
            return False
        opened=navigation.open("open_event_origins", self)
        if opened is not None:return opened
        self._close_event_origins();self.event_origins_dialog=navigation.open("CurrentEventBattlesDialog", stage_id=self.stage_id,parent=self);self.event_origins_dialog.show();return True

    def _close_tomimi(self):
        child=self.tomimi_dialog;self.tomimi_dialog=None
        if child is not None:child.close();child.deleteLater()

    def open_tomimi(self):
        if self.result is None:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.data_ref.tomimi_reference import target
        reference=target(self.result)
        if reference is None:return False
        from rouge.ui.tomimi_view import open_reference
        return open_reference(self,reference)

    def _close_readers(self):
        self._close_tomimi()
        self._close_guest_material()
        self._close_guest_crystals()
        self._close_guest_knights()
        self._close_route_itinerary()
        self._close_stage_objects()
        self._close_enemy_spawns()
        self._close_boss_documents()
        self._close_sun_boss()
        self._close_shop_vault()
        self.rewards._close_shop_vault()
        self._close_elbert()
        self._close_hanko()
        from rouge.ui.player_reference_window import ReferenceWindow
        window = self.window()
        # A history switch retains its source. Clearing settlement here would
        # invalidate the newly registered grid while it is still being shown.
        if not isinstance(window, ReferenceWindow) or not window.switching:
            self.settlement.clear_reference()
        self._close_spawn_candidates()
        self._close_map_positions()
        self._close_event_origins()

    def closeEvent(self, event):
        self._close_readers()
        super().closeEvent(event)

    def _close_shop_vault(self):
        child=getattr(self,'shop_vault_dialog',None)
        if child is not None:
            child.panel.clear_reference();child.close()
        self.shop_vault_dialog=None

    def _sync_shop_vault(self,keep):
        from rouge.data_ref import current_cannot_reference as reader
        target=reader.target_for_enemy(self.stage_id,self.enemy_key) if self.result is not None and self.enemy_key is not None else None
        available=target is not None
        self.shop_vault_button.setVisible(available);self.shop_vault_button.setEnabled(available)
        child=getattr(self,'shop_vault_dialog',None)
        if child is not None and child.isVisible():
            if not keep:self._close_shop_vault()
            elif not available:child.panel.clear_reference()
            else:child.panel.refresh_reference()
        return target

    def open_shop_vault(self):
        if self.result is None or self.enemy_key is None:return False
        if self.enemy_combo.currentData()!=self.enemy_key:
            self._close_shop_vault();return False
        if model.stage_reference(self.stage_id)!=self.result:
            self._clear();return False
        target=self._sync_shop_vault(True)
        if target is None:
            self._close_shop_vault();return False
        opened=navigation.open("open_cannot_reader", self,target)
        if opened is not None:return opened
        self._close_shop_vault();self.shop_vault_dialog=navigation.open("CurrentCannotDialog", target,self)
        if self.shop_vault_dialog.panel.result is None:
            self._close_shop_vault();self.shop_vault_button.hide();self.shop_vault_button.setEnabled(False);return False
        self.shop_vault_dialog.show();return True

    def _close_enemy_spawns(self):
        child=getattr(self,'enemy_spawns_dialog',None)
        if child is not None:child.panel.clear_reference(notify=False);child.close()
        self._enemy_spawns_source_invalidated()
        self.enemy_spawns_dialog=None
    def _enemy_spawns_source_invalidated(self):
        child=getattr(self,'enemy_spawns_position_dialog',None)
        if child is not None:child.panel.clear_reference();child.close()
        self.enemy_spawns_position_dialog=None
    def _sync_enemy_spawns(self,keep):
        available=self.result is not None and self.enemy_key is not None
        self.enemy_spawns_button.setVisible(available);self.enemy_spawns_button.setEnabled(available)
        child=getattr(self,'enemy_spawns_dialog',None)
        if child is not None and child.isVisible():
            if not keep or not available or child.panel.enemy_key!=self.enemy_key:self._close_enemy_spawns()
            else:child.panel.refresh_reference()
    def _enemy_spawns_action_selected(self,key,*,reader=None):
        if reader is None:
            child=getattr(self,'enemy_spawns_dialog',None)
            reader=child.panel if child is not None else None
        if self.result is None or reader is None or reader.result is None:return False
        if reader.result['battle_source_identity']!=self.result['source_identity']or reader.enemy_key!=self.enemy_key:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.data_ref.current_enemy_spawns import resolve_action
        if resolve_action(reader.result,key)is None:reader.clear_reference();return False
        action=next((a for a in self.result['actions']if a['key']==key),None)
        if action is None:return False
        return self.focus_action(action)
    def _enemy_spawns_position_requested(self,key):
        okay=self._enemy_spawns_action_selected(key)and self.open_action_positions()
        if okay:self.enemy_spawns_position_dialog=self.action_position_dialog
        return okay
    def open_enemy_spawns(self):
        if self.result is None or self.enemy_key is None:return False
        if self.enemy_combo.currentData()!=self.enemy_key:self._close_enemy_spawns();return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.ui.battle_tool_readers import open_tool
        opened=open_tool(self,'enemy_spawns')
        if opened is not None:return opened
        from rouge.ui.current_enemy_spawns_view import CurrentEnemySpawnsDialog
        self._close_enemy_spawns();self.enemy_spawns_dialog=CurrentEnemySpawnsDialog(self.stage_id,self.enemy_key,self)
        panel=self.enemy_spawns_dialog.panel
        if panel.result is None:self._close_enemy_spawns();return False
        panel.actionSelected.connect(self._enemy_spawns_action_selected);panel.actionPositionRequested.connect(self._enemy_spawns_position_requested);panel.sourceInvalidated.connect(self._enemy_spawns_source_invalidated)
        self.enemy_spawns_dialog.show();return True

    def _close_stage_objects(self):
        child=getattr(self,'stage_objects_dialog',None)
        if child is not None:child.panel.clear_reference(notify=False);child.close()
        self.stage_objects_dialog=None
    def _sync_stage_objects(self,keep):

        child=getattr(self,'stage_objects_dialog',None)
        if child is not None and child.isVisible():
            if not keep:self._close_stage_objects()
            else:child.panel.refresh_reference()
    def _stage_objects_action_selected(self,key,*,reader=None):
        if reader is None:
            child=getattr(self,'stage_objects_dialog',None)
            reader=child.panel if child is not None else None
        if self.result is None or reader is None or reader.result is None:return False
        if reader.result['battle_source_identity']!=self.result['source_identity']:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.data_ref.current_stage_objects import resolve
        row=reader.selected();action=reader.selected_action(row=row)
        if row is None or action is None or action['key']!=key or resolve(reader.result,row['key'],key)is None:reader.clear_reference();return False
        return self.focus_action(action)
    def open_stage_objects(self):
        if self.result is None:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.ui.battle_tool_readers import open_tool
        opened=open_tool(self,'stage_objects')
        if opened is not None:return opened
        from rouge.ui.current_stage_objects_view import CurrentStageObjectsDialog
        self._close_stage_objects();self.stage_objects_dialog=CurrentStageObjectsDialog(self.stage_id,self)
        child=self.stage_objects_dialog
        if child.panel.result is None or child.panel.result['battle_source_identity']!=self.result['source_identity']:self._close_stage_objects();return False
        child.panel.actionSelected.connect(self._stage_objects_action_selected);child.show();return True

    def _close_route_itinerary(self):
        child=getattr(self,'route_itinerary_dialog',None)
        if child is not None:child.panel.clear_reference(notify=False);child.close()
        self.route_itinerary_dialog=None
    def _sync_route_itinerary(self,keep):
        self.route_itinerary_button.setEnabled(self.result is not None)
        child=getattr(self,'route_itinerary_dialog',None)
        if child is not None and child.isVisible():
            if not keep:self._close_route_itinerary()
            else:child.panel.refresh_reference()
    def _route_itinerary_action_selected(self,key,*,reader=None):
        if reader is None:
            child=getattr(self,'route_itinerary_dialog',None)
            reader=child.panel if child is not None else None
        if self.result is None or reader is None or reader.result is None:return False
        if reader.result['battle_source_identity']!=self.result['source_identity']:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.data_ref.current_route_itinerary import resolve
        route=reader.selected_route();action=reader.selected_action(route=route)
        if action is None or action['key']!=key or resolve(reader.result,route['key']if route else None,action_key=key)is None:reader.clear_reference();return False
        return self.focus_action(action)
    def open_route_itinerary(self):
        if self.result is None:return False
        if model.stage_reference(self.stage_id)!=self.result:self._clear();return False
        from rouge.ui.battle_tool_readers import open_tool
        opened=open_tool(self,'route_itinerary')
        if opened is not None:return opened
        from rouge.ui.current_route_itinerary_view import CurrentRouteItineraryDialog
        self._close_route_itinerary();self.route_itinerary_dialog=CurrentRouteItineraryDialog(self.stage_id,self);child=self.route_itinerary_dialog
        if child.panel.result is None or child.panel.result['battle_source_identity']!=self.result['source_identity']:self._close_route_itinerary();return False
        child.panel.actionSelected.connect(self._route_itinerary_action_selected);child.show();return True


from rouge.ui.chrome.player_window_frame import PlayerDialog


def size_battle_window(dialog):
    area=dialog.screen().availableGeometry()
    dialog.resize(min(800,area.width()-40),min(340,area.height()-40))


class CurrentBattleDialog(PlayerDialog):
    def __init__(self,stage_id,parent=None):
        super().__init__(parent);self.setWindowTitle('固定关卡预览')
        layout=QVBoxLayout(self);self.panel=CurrentBattlePanel(stage_id);layout.addWidget(self.panel)
        readable(self);size_battle_window(self)

    def closeEvent(self, event):
        self.panel._close_readers()
        super().closeEvent(event)


def make_battle_reader(identity, parent, *, historical=False, config=None, page_owner=None):
    from rouge.ui.chrome.popover import ToolPopover
    from rouge.ui.chrome.reference_style import REFERENCE_STYLE
    panel=CurrentBattlePanel(identity, interactive=page_owner is not None)
    if panel.result is None:panel.deleteLater();return None
    if not historical:
        run = getattr(getattr(page_owner, 'owner', None), 'run', None)
        if run is not None:
            panel.set_run_context(run.state)
        elif config is not None:
            panel.set_context(config)
    title=panel.result['name']+' · 固定作战预览'
    if page_owner is None:
        dialog=ToolPopover(title,panel,parent,object_name='mapReferenceWindow',extra_style=REFERENCE_STYLE)
    else:
        from rouge.ui.player_reference_window import ToolPage
        dialog=ToolPage(title,panel,page_owner,object_name='mapReferenceWindow',extra_style=REFERENCE_STYLE)
    dialog.panel=panel;size_battle_window(dialog)
    dialog.finished.connect(panel._close_readers)
    return dialog
