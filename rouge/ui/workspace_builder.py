"""Build the full calculation and diagnostic tabs only on explicit entry."""
from PySide6.QtWidgets import QPushButton

from rouge.data_ref.catalog import catalog
from rouge.data_ref.record_flags import active_record
from rouge.ui.player_reference_notes import install as install_reference_notes


def build_workspace(window):
    from rouge.ui.battle_view import BattlePreviewPanel
    from rouge.ui.node_catalog_view import NodeCatalogPanel
    include_historical_route_diagnostics = window.include_historical_route_diagnostics
    from rouge.ui.player_workspace import PlayerWorkspace
    if window.diagnostic_layout:
        from rouge.ui.diagnostic_workspace import DiagnosticWorkspace
        tabs=DiagnosticWorkspace()
    else:tabs = PlayerWorkspace(developer_tools=include_historical_route_diagnostics)
    window.workspace=tabs
    window.setCentralWidget(tabs)
    tabs.addTab(window.make_capture_tab(), '采样测试')
    window.damage_page=window.make_damage_tab();tabs.addTab(window.damage_page, '伤害测试')
    window.chat_page=window.make_chat_tab();tabs.addTab(window.chat_page, '聊天分析')
    window.exploration_map_tab=window.make_map_tab()
    tabs.addTab(window.exploration_map_tab, '地图预览')
    window.battle_preview=BattlePreviewPanel()
    window.battle_preview.stageSelected.connect(window.select_battle_stage)
    window.battle_preview.currentStageReferenceRequested.connect(lambda _stage:window.open_calculation_target(source='stage'))
    window.battle_preview.entryEventSelected.connect(window.show_battle_event_reference)
    tabs.addTab(window.battle_preview,'战斗计算参考')
    window.node_catalog=NodeCatalogPanel()
    window.node_catalog.bind_button.clicked.disconnect(window.node_catalog.bind_current_node)
    window.node_catalog.bind_button.clicked.connect(window.show_selected_map_node_contents)
    window.node_catalog.stageSelected.connect(window.show_catalog_battle)
    window.node_catalog.mapNodeSelected.connect(window.show_catalog_map_node)
    tabs.addTab(window.node_catalog,'本图节点')
    tabs.combine_map_and_node(window.exploration_map_tab,window.node_catalog)
    from rouge.ui.expansion_view import ExpansionUpdatePanel
    window.common_reference_panels={}
    window.common_reference_categories={}
    for name,label,categories in (
        ('battle','战斗预览',('stages',)),
        ('events','节点事件',('scenes','choices','regions','endings')),
        ('items','藏品与零件',('relics','scrap')),
        ('setup','探索设置',('squads','difficulty','initial')),
    ):
        panel=ExpansionUpdatePanel(categories=categories,full_catalog=True,defer_population=not window.diagnostic_layout)
        window.common_reference_panels[name]=panel
        for category in categories:window.common_reference_categories[category]=name
        tabs.addTab(panel,label)
    tabs.activePageChanged.connect(window._common_page_changed)
    tabs.addTab(window.inventory_panel,'本局藏品')
    from rouge.ui.offline_tools_view import OfflineToolsPanel
    window.offline_tools=OfflineToolsPanel(include_historical_route_diagnostics=include_historical_route_diagnostics)
    window.offline_tools.mapNodeSelected.connect(window.show_catalog_map_node)
    tabs.addTab(window.offline_tools,'局外工具')
    window.offline_tools.set_stage(window.target_stage.currentData())
    from rouge.ui.paired_calibration_view import PairedCalibrationPanel
    window.paired_calibration=PairedCalibrationPanel()
    tabs.addTab(window.paired_calibration,'前后校准')
    if include_historical_route_diagnostics:
        from rouge.ui.route_constraints_view import RouteConstraintsPanel
        window.route_constraints=RouteConstraintsPanel()
        window.route_constraints.mapNodeSelected.connect(window.show_catalog_map_node)
        tabs.addTab(window.route_constraints,'路线约束')
        from rouge.ui.route_resident_review_view import ResidentRouteReviewPanel
        window.resident_route_review=ResidentRouteReviewPanel()
        window.resident_route_review.mapNodeSelected.connect(window.show_catalog_map_node)
        tabs.addTab(window.resident_route_review,'居民路线')
        from rouge.ui.route_resource_ledger_view import RouteResourceLedgerPanel
        window.route_resource_ledger=RouteResourceLedgerPanel()
        window.route_resource_ledger.mapNodeSelected.connect(window.show_catalog_map_node)
        tabs.addTab(window.route_resource_ledger,'路线资源')
        from rouge.ui.route_scenarios_view import RouteScenarioMatrixPanel
        window.route_scenarios=RouteScenarioMatrixPanel()
        window.route_scenarios.mapNodeSelected.connect(window.show_catalog_map_node)
        tabs.addTab(window.route_scenarios,'多情景路线')
        from rouge.ui.route_continuation_view import RouteContinuationPanel
        window.route_continuation=RouteContinuationPanel()
        window.route_continuation.mapNodeSelected.connect(window.show_catalog_map_node)
        tabs.addTab(window.route_continuation,'路线续接')
    from rouge.ui.inventory_capacity_view import InventoryCapacityPanel
    window.inventory_capacity=InventoryCapacityPanel()
    tabs.addTab(window.inventory_capacity,'零件箱整理')
    from rouge.ui.attack_state_sequence_view import AttackStateSequencePanel
    window.attack_state_sequence=AttackStateSequencePanel()
    tabs.addTab(window.attack_state_sequence,'攻击状态序列')
    from rouge.ui.timing_calibration_view import TimingCalibrationPanel
    window.timing_calibration=TimingCalibrationPanel()
    tabs.addTab(window.timing_calibration,'时刻校准')
    from rouge.ui.bounded_calibration_view import BoundedCalibrationPanel
    window.bounded_calibration=BoundedCalibrationPanel()
    tabs.addTab(window.bounded_calibration,'有界校准')
    from rouge.ui.calibration_experiment_view import CalibrationExperimentPanel
    window.calibration_experiment=CalibrationExperimentPanel()
    tabs.addTab(window.calibration_experiment,'多记录实验')
    from rouge.ui.recipient_native_ratio_view import RecipientNativeRatioPanel
    window.recipient_native_ratio=RecipientNativeRatioPanel()
    tabs.addTab(window.recipient_native_ratio,'HP原值资格')
    from rouge.ui.relic_order_precision_view import RelicOrderPrecisionPanel
    window.relic_order_precision=RelicOrderPrecisionPanel()
    tabs.addTab(window.relic_order_precision,'藏品处理精度')
    window._scenario_receivers = (
        window.offline_tools.set_scenario, window.paired_calibration.set_scenario,
        window.attack_state_sequence.set_context, window.timing_calibration.set_scenario,
        window.bounded_calibration.set_scenario, window.calibration_experiment.set_scenario,
        window.recipient_native_ratio.set_context, window.relic_order_precision.set_context,
    )
    from rouge.ui.technology_view import TechnologyReferencePanel
    window.technology_reference=TechnologyReferencePanel(account_path=window.account_cache.path.with_name('technology-state.json'))
    tabs.addTab(window.technology_reference,'长期科技')
    window.battle_preview.set_stage(window.target_stage.currentData())
    selected=window.last_observed_operator or window.run.state.get('selected_operator')
    if not selected:
        available=[key for key,member in window.run.state['operators'].items() if key in catalog()['operators'] and active_record(member,'present')]
        if len(available)==1:selected=available[0]
    if selected:window.select_operator(selected)
    window.update_operator()
    if window.pending_stage:
        window.apply_stage(window.pending_stage)
    window.load_settings()
    window.sync_run_config()
    window.sync_run_relics()
    window.render_map()
    from rouge.ui.player_context import ContextBar
    window.context_bar=ContextBar(window.run,window.open_recent_content,window)
    window.addToolBar(window.context_bar)
    install_reference_notes(window)
    window.notes_button=QPushButton('场景笔记');window.notes_button.clicked.connect(window.open_scene_notes)
    window.context_bar.addWidget(window.notes_button)
    window.compact_button=QPushButton('助手小窗');window.compact_button.clicked.connect(window.show_compact)
    window.context_bar.addWidget(window.compact_button)
    window.back_button=QPushButton('返回上页');window.back_button.setEnabled(bool(tabs._history))
    window.back_button.clicked.connect(tabs.go_back);tabs.backAvailable.connect(window.back_button.setEnabled)
    window.context_bar.addWidget(window.back_button)
    from PySide6.QtGui import QShortcut,QKeySequence
    window.back_shortcut=QShortcut(QKeySequence('Alt+Left'),tabs);window.back_shortcut.activated.connect(tabs.go_back)
    if window.diagnostic_layout:
        from rouge.ui.player_action_menu import ButtonMenu
        window.context_bar.hide();window.run_cards.hide();window.capture_details.toggle.setChecked(True);window.damage_tools_fold.toggle.setChecked(True)
        for menu in window.findChildren(ButtonMenu):menu.expose_original_controls()
        from rouge.ui.diagnostic_workspace import record_layout
        record_layout(window,'constructed')
