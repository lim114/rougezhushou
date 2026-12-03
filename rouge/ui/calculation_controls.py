from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QPushButton, QLabel, QComboBox, QPlainTextEdit, QLineEdit, QSpinBox, QCheckBox, QListWidget, QListWidgetItem, QScrollArea, QDialog, QTableWidget, QTableWidgetItem, QGridLayout
from rouge.data_ref.catalog import catalog, operator_profiles, stage_previews
from rouge.data_ref.relic_matching import mechanics
from rouge.data_ref.offline_scope import partition
from rouge.ui.view_catalog import operator_groups, stage_groups, SubjectPicture, profession_branch_icons
from rouge.ui.branch_choice import BranchChoice
from rouge.ui.numeric_control import number

class CalculationControls:
    def make_damage_tab(self):
        from rouge.data_ref.operator_options import OPTIONS
        tab = QWidget()
        layout = QVBoxLayout(tab)
        selectors=QFormLayout();layout.addLayout(selectors)
        from rouge.data_ref.expansion_reference import LEGACY_NOTICE
        self.damage_version_notice=QLabel(LEGACY_NOTICE);self.damage_version_notice.setWordWrap(True)
        scope=QLabel('计算基准：更新前档案');scope.setToolTip(LEGACY_NOTICE);layout.addWidget(scope)
        self.calculation_scope=QComboBox();self.calculation_scope.addItem('套用本局分队与难度','run');self.calculation_scope.addItem('档案预览：不套用分队与难度','archive')
        self.calculation_scope.setToolTip('档案预览保留当前培养、藏品和目标设置，仅移除本局分队与难度修正。')
        self.calculation_scope.currentIndexChanged.connect(lambda:self.calculate())
        selectors.addRow('计算方式',self.calculation_scope)
        columns = QHBoxLayout()
        form = QFormLayout()
        self.damage_form=form
        self.operator = QComboBox()
        profiles=operator_profiles()
        self.operator_choices=BranchChoice(self.operator,operator_groups(profiles,catalog()['operators']),
            overview_label='总览（已招募）',overview=self.recruited_operator_ids(),empty_label='本局尚无已确认招募干员',
            branch_icons=profession_branch_icons())
        self.operator_choices.select_value('kaltsit',emit=False)
        self.operator.currentIndexChanged.connect(self.update_operator)
        selectors.addRow('职业 / 干员',self.operator_choices)
        self.operator_picture=SubjectPicture();form.addRow(self.operator_picture)
        self.use_run_training=QCheckBox('使用本局已读培养')
        self.use_run_training.setToolTip('培养来源与当前预览条件见下方说明。')
        self.use_run_training.setChecked(True)
        self.use_run_training.toggled.connect(lambda:self.update_operator())
        form.addRow(self.use_run_training)
        self.elite=QLabel('未确认')
        self.level=QSpinBox()
        self.level.setRange(1,90);self.level.setValue(90)
        self.trust=QLabel('未确认')
        self.potential=QLabel('未确认')
        self.module=QLabel('未确认')
        training=QHBoxLayout()
        training.addWidget(self.level)
        restore_level=QPushButton('使用读取等级')
        restore_level.clicked.connect(lambda:self.update_operator())
        training.addWidget(restore_level)
        form.addRow('等级（可模拟调整）',training)
        form.addRow('精英阶段（自动读取）',self.elite)
        form.addRow('信赖（自动读取）',self.trust)
        form.addRow('潜能（自动读取）',self.potential)
        form.addRow('模组（自动读取）',self.module)
        self.training_status=QLabel('进入干员详情页，由后台采样自动读取；未确认字段不冒充当前状态。')
        self.training_status.setWordWrap(True)
        form.addRow(self.training_status)
        self.level.valueChanged.connect(self.level_changed)
        self.skill = QComboBox()
        self.skill.setIconSize(QSize(28,28))
        self.skill.currentIndexChanged.connect(self.skill_changed)
        selectors.addRow('技能',self.skill)
        self.skill_picture=SubjectPicture(edge=48);form.addRow(self.skill_picture)
        self.rank=QLabel('未确认')
        form.addRow('技能等级（自动读取）',self.rank)
        self.account_skill_reference_key=None
        self.account_skill_reference=QCheckBox('选择账号已读技能等级作局外模拟参考（仅当前技能）')
        self.account_skill_reference.toggled.connect(lambda:self.update_skill_options())
        form.addRow(self.account_skill_reference)
        self.run_common_skill_reference=QCheckBox('选择本局已读公共等级作其它技能的局外参考')
        self.run_common_skill_reference.toggled.connect(lambda:self.update_skill_options())
        form.addRow(self.run_common_skill_reference)
        self.skill_cultivation_row=None
        self.skill_cultivation_explanation=QLabel('')
        self.skill_cultivation_explanation.setWordWrap(True)
        form.addRow('技能培养来源与资格',self.skill_cultivation_explanation)
        form.setRowVisible(self.skill_cultivation_explanation,False)
        self.attack=QLabel('由培养档案计算')
        # Kept as an internal compatibility value; the visible result includes effects.
        self.attack.hide()
        self.deployment_elapsed=number(0,3600,2)
        form.addRow('预计在场时间（秒，影响银灰天赋）',self.deployment_elapsed)
        self.healing_targets=QSpinBox()
        self.healing_targets.setRange(0,100);self.healing_targets.setValue(1)
        form.addRow('满额受疗目标数（当前技能）',self.healing_targets)
        self.continuous_attacks=QCheckBox('持续进行普攻以回复技力')
        self.continuous_attacks.setChecked(True)
        self.continuous_attacks.setToolTip('声明估算时是否持续普攻；自然回复技能也可能通过适用的天赋或藏品使用此条件。显示此项不表示必有额外技力。未核验的技力来源仅作资料参考，未知回转保持未知。')
        self.continuous_attacks.toggled.connect(lambda:self.calculate())
        form.addRow('普攻回技力条件',self.continuous_attacks)
        self.defense = number(0,100000,0)
        self.target_stage=QComboBox()
        self.target_stage_choices=BranchChoice(self.target_stage,
            stage_groups({sid:s for sid,s in catalog()['stages'].items() if sid in stage_previews()}),
            overview_label='总览（全部关卡）',placeholder='手动目标测试')
        self.target_enemy=QComboBox();self.target_enemy.addItem('选择关卡候选敌人',None)
        self.target_enemy_choices=BranchChoice(self.target_enemy,[],overview_label='总览（当前关卡）',
            placeholder='选择关卡候选敌人')
        form.addRow('层数 / 目标关卡',self.target_stage_choices)
        form.addRow('档次 / 目标敌人',self.target_enemy_choices)
        self.target_enemy_picture=SubjectPicture();form.addRow(self.target_enemy_picture)
        form.setRowVisible(self.target_enemy_picture,False)
        self.target_stage.currentIndexChanged.connect(self.update_target_enemies)
        self.target_enemy.currentIndexChanged.connect(self.update_enemy_context)
        self.orb_mode=QComboBox()
        self.orb_mode.addItem('阶段/来源列未确认；仅显示未减伤参考','unknown')
        self.orb_mode.addItem('全程行动模式；所有来源均在目标占据列内','active_same_column')
        self.orb_mode.addItem('全程行动模式；所有来源均在目标占据列外','active_other_column')
        form.addRow('源阶方情景（测试）',self.orb_mode)
        form.setRowVisible(self.orb_mode,False)
        self.orb_mode.currentIndexChanged.connect(lambda:self.calculate())
        form.addRow('手动目标防御（测试）',self.defense)
        self.resistance = number(0,100,1)
        form.addRow('手动目标法抗 %（测试）',self.resistance)
        self.window_seconds = number(40,3600,2)
        self.limit_window = QCheckBox('使用指定观察窗口（秒）')
        self.limit_window.setToolTip('只改变当前技能模型的观察范围，不把输入秒数当作技能持续时间；实际已计窗口见报告。已计窗口为0秒时不计算窗口平均DPS/HPS，未定位来源与未知回转仍保持原说明。')
        self.window_seconds.setToolTip('只改变当前技能模型的观察范围，不把输入秒数当作技能持续时间；实际已计窗口见报告。已计窗口为0秒时不计算窗口平均DPS/HPS，未定位来源与未知回转仍保持原说明。')
        self.limit_window.toggled.connect(lambda:self.calculate())
        self.window_seconds.valueChanged.connect(lambda:self.calculate())
        form.addRow(self.limit_window,self.window_seconds)
        self.frame_timing=QCheckBox('使用逐帧时序估算（未校准项会标注）')
        self.frame_timing.setChecked(True)
        form.addRow(self.frame_timing)
        self.normal_animation_reference=QComboBox()
        self.skill_animation_reference=QComboBox()
        self.animation_preview_key=None;self.animation_previews={}
        for title,widget in (('普攻阶段原版动作参考',self.normal_animation_reference),
                             ('技能阶段原版动作参考',self.skill_animation_reference)):
            form.addRow(title,widget)
            widget.setToolTip('可选的局外时序参考；默认不选。部分默认外观与模式的静态动作选择已核验；动画内事件帧仅为条件参考，实际外观、回调和起止相位仍待核验。不会写入培养或本局记忆。')
            widget.currentIndexChanged.connect(lambda:self.calculate())
        self.chen_motion_orientation=QComboBox()
        self.chen_motion_orientation.addItem('不显示原版阶段资料',None)
        self.chen_motion_orientation.addItem('正面原版动作资料','Front')
        self.chen_motion_orientation.addItem('背面原版动作资料','Back')
        self.chen_motion_orientation.addItem('正背面原版动作对照','both')
        self.chen_motion_preview_key=None;self.chen_motion_previews={}
        form.addRow('陈原版阶段资料',self.chen_motion_orientation)
        form.setRowVisible(self.chen_motion_orientation,False)
        self.chen_motion_orientation.setToolTip('仅显示当前技能的原版动作资源长度与全部命名事件；不排程多段伤害，不补齐斩击结束、剑气碰撞或技能结束。连续与逐帧模式均可查看，不写入培养或本局记忆。')
        self.chen_motion_orientation.currentIndexChanged.connect(lambda:self.calculate())
        self.timing_scenario=QPlainTextEdit()
        self.timing_scenario.setMaximumHeight(85)
        self.timing_scenario.setPlaceholderText('可留空。情景JSON示例：{"target_windows":[[0,5],[8,20]],"movement_windows":[[2,3]]}')
        self.timing_scenario.setToolTip('秒数以技能开启为0；初动使用initial_target_windows等独立部署时间轴。此处为测试情景，当前尚未从战斗画面自动跟踪。动画参考值会自动加载；不要在这里填写培养属性。区间按30Hz模拟帧换算，换算后结束须晚于开始。关闭逐帧时，明确的空供靶列表（target_windows:[]）取消适用的敌方普通攻击与瞬时命中参考；独立单位仅消费各自的空供靶声明，友方潜在治疗另按受疗条件处理，独立或未定位来源仍保留各自条件。永久攻击在空供靶时保留出手与相应技力参考，但不产生已建模敌方命中；独立音符的实际碰撞仍按原说明保持未知。非空供靶、移动和中断区间不在连续模式下逐帧调度；目标消失声明继续按原范围处理，未知时钟不补算。')
        self.timing_preview_key=None;self.timing_previews={}
        form.addRow('战斗时序情景（测试，可留空）',self.timing_scenario)
        self.frame_timing.toggled.connect(lambda:self.calculate())
        self.timing_scenario.textChanged.connect(lambda:self.calculate())
        self.relic_context=QPlainTextEdit()
        self.relic_context.setMaximumHeight(65)
        self.relic_context.setPlaceholderText('测试条件 JSON，例如 {"gold":25,"deployed_casters":2}；留空使用本局已确认记录')
        self.relic_context.setToolTip('只使用当前藏品所需条件；测试值不写入本局记忆。实际在场术师不能用队伍术师人数代替；应急身份从队伍标识读取。')
        self.relic_context_previews={}
        form.addRow('当前藏品条件（测试）',self.relic_context)
        form.setRowVisible(self.relic_context,False)
        self.relic_context.textChanged.connect(lambda:self.calculate())
        self.target_buff_status=QLabel('个人强化归属尚未确认')
        self.target_buff_status.setWordWrap(True)
        form.addRow('本局个人强化（读取）',self.target_buff_status)
        self.target_buff_test=QCheckBox('测试定向强化（不写入本局记忆）')
        form.addRow(self.target_buff_test)
        self.target_buff_list=QListWidget();self.target_buff_list.setMaximumHeight(110)
        form.addRow('当前干员强化测试',self.target_buff_list)
        form.setRowVisible(self.target_buff_list,False)
        self.target_preview_operator=None;self.target_buff_previews={}
        self.target_buff_test.toggled.connect(lambda:self.calculate())
        self.target_buff_list.itemChanged.connect(lambda:self.calculate())
        self.cooperative = QCheckBox('协同攻击持续覆盖同一目标')
        form.addRow('银灰 S3',self.cooperative)
        self.fragile = QCheckBox('全程计该技能脆弱（不勾选则全程未计）')
        self.fragile.setChecked(True)
        form.addRow('银灰 S3',self.fragile)
        self.charge_count = QSpinBox()
        self.charge_count.setRange(0,100)
        form.addRow('机械师 S3 命中冲锋次数',self.charge_count)
        self.shield_breaks = QSpinBox()
        self.shield_breaks.setRange(0,100)
        form.addRow('机械师 S2 本次实际/预计总破屏次数',self.shield_breaks)
        self.shield_breaks.setToolTip('本体与结构性原理的爆炸中，命中当前目标的总次数。用于条件估算，不自动推断弹药消耗。')
        self.barrier_ledger_button=QPushButton('打开有序入伤屏障账本（局外声明）')
        self.barrier_ledger_button.clicked.connect(self.show_barrier_ledger)
        self.shield_grant_button=QPushButton('初始屏障与藏品生命参考')
        self.shield_grant_button.clicked.connect(self.show_shield_grants)
        self.shield_inventory_button=QPushButton('按来源汇总屏障与溢出门（局外声明）')
        self.shield_inventory_button.clicked.connect(self.show_shield_inventory)
        self.explosion_values_button=QPushButton('爆炸双分支定点计算（独立快照）')
        self.explosion_values_button.clicked.connect(self.show_explosion_values)
        from rouge.ui.player_context import Fold
        mechanism_tools=QWidget();mechanism_layout=QVBoxLayout(mechanism_tools)
        for button in(self.barrier_ledger_button,self.shield_grant_button,self.shield_inventory_button,self.explosion_values_button):mechanism_layout.addWidget(button)
        self.mechanist_reference_tools=Fold('技能机制资料（技术核对）',mechanism_tools)
        self.mechanist_reference_tools.toggle.setToolTip('供核对机制与声明算例使用，需要原始字段；普通属性与技能结果可直接阅读下方中文报告。')
        form.addRow(self.mechanist_reference_tools)
        self.shield_duration_known=QCheckBox('指定本次技能结束时间（含手动停止）')
        self.shield_duration=number(30,3600,2)
        self.shield_duration.setMinimum(.01)
        self.shield_duration.setEnabled(False)
        self.shield_duration_known.toggled.connect(self.shield_duration.setEnabled)
        form.addRow(self.shield_duration_known,self.shield_duration)
        self.activation_count = QSpinBox()
        self.activation_count.setRange(0,100)
        self.activation_count.setValue(1)
        form.addRow('银灰 S2 本体施放次数',self.activation_count)
        self.companion_attack = number(1000,100000,0)
        form.addRow('银灰 S2 受益者实际攻击',self.companion_attack)
        self.stacks = QSpinBox()
        self.stacks.setRange(0,2)
        form.addRow('银灰 S2 部署触发叠层',self.stacks)
        self.model_option_widgets=[]
        for operator,entries in OPTIONS.items():
            for key,label,default,maximum,skills in entries:
                if key=='healing_targets':continue
                if default is None:
                    from rouge.ui.susuro_healing_view import RecipientRatioInput
                    widget=RecipientRatioInput()
                    widget.setToolTip('受疗者独立生命比例情景；不使用干员自身生命、缺失生命或截图百分比推断。基包LE比较有Q32.32容差，恰好50%也生效；实际血量变化及时钟未知。')
                    if key=='guardian_healing_target_hp_ratio':
                        widget.setToolTip('受疗者独立固定生命比例；古米LT阈值减容差，黍LE阈值加容差。实际血量变化、友方获取与治疗时钟未知。')
                    widget.valueChanged.connect(lambda:self.calculate())
                elif isinstance(default,bool):
                    widget=QCheckBox(label);widget.setChecked(default)
                    widget.toggled.connect(lambda:self.calculate())
                elif isinstance(default,int):
                    widget=QSpinBox();widget.setRange(0,maximum);widget.setValue(default)
                    if key=='amiya_hit_targets':widget.setMinimum(1)
                    widget.valueChanged.connect(lambda:self.calculate())
                else:
                    widget=number(default,maximum,2)
                    widget.valueChanged.connect(lambda:self.calculate())
                form.addRow(label,widget)
                form.setRowVisible(widget,False)
                self.model_option_widgets.append((operator,key,skills,widget))
        self.condition_cultivation_rows=[]
        self.condition_cultivation_explanation=QLabel('')
        self.condition_cultivation_explanation.setWordWrap(True)
        form.addRow('条件培养来源',self.condition_cultivation_explanation)
        form.setRowVisible(self.condition_cultivation_explanation,False)
        from rouge.engine.condition_cultivation import TARGET_OPERATORS,TARGET_FIELDS
        for owner,key,skills,widget in self.model_option_widgets:
            if owner not in TARGET_OPERATORS or key not in TARGET_FIELDS:continue
            signal=widget.toggled if isinstance(widget,QCheckBox) else widget.valueChanged
            signal.connect(lambda _value:self.update_condition_cultivation_explanations(
                self.operator.currentData(),self.skill.currentData()))
        columns.addLayout(form,1)
        relic_layout = QVBoxLayout()
        self.auto_relics=QCheckBox('使用本局自动读取的藏品')
        self.auto_relics.setChecked(True)
        self.auto_relics.toggled.connect(self.sync_run_relics)
        relic_layout.addWidget(self.auto_relics)
        self.relic_filter = QLineEdit()
        self.relic_filter.setPlaceholderText('搜索藏品；选中的藏品参与算例')
        self.relic_filter.textChanged.connect(self.filter_relics)
        relic_layout.addWidget(self.relic_filter)
        self.relic_list = QListWidget()
        for rid,relic in catalog()['relics'].items():
            proof=mechanics()['relics'][rid]
            active,reference,pending,reference_pending=partition(proof,rid)
            labels={'numeric':'有数值规则','conditional':'需条件','partial':'部分规则','pending':'机制待接入','non_output':'无输出加成'}
            label='仅作效果资料' if (reference or reference_pending) and not (active or pending) else '稳定部分可算，战斗部分仅资料' if reference or reference_pending else labels[proof['status']]
            if proof.get('recipient_binding'):label='需确认当前干员强化归属'
            item = QListWidgetItem(relic['name']+' ['+label+']')
            item.setData(Qt.ItemDataRole.UserRole,rid)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            item.setToolTip((relic.get('usage') or '')+'\n'+label+'\n'+ '、'.join(pending)+'\n来源：'+proof['source'])
            self.relic_list.addItem(item)
        relic_layout.addWidget(self.relic_list)
        self.relic_list.itemChanged.connect(lambda:self.calculate() if not self.auto_relics.isChecked() else None)
        columns.addLayout(relic_layout,1)
        input_widget=QWidget();input_widget.setLayout(columns)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(input_widget)
        scroll.setMinimumHeight(220);scroll.setMaximumHeight(320)
        from rouge.ui.collapsible_section import QCollapsible
        self.damage_settings_fold=QCollapsible('培养、藏品与目标设置',collapsedIcon='›',expandedIcon='⌄')
        self.damage_settings_fold.addWidget(scroll);self.damage_settings_fold.collapse(animate=False);layout.addWidget(self.damage_settings_fold)
        calculate = QPushButton('重新计算')
        calculate.clicked.connect(self.calculate)
        report_actions=QHBoxLayout();report_actions.addWidget(QLabel('查看结果'))
        self.damage_sections=QComboBox();self.damage_sections.setAccessibleName('跳转到结果分组')
        self.damage_sections.addItem('总览',None);report_actions.addWidget(self.damage_sections,1)
        report_actions.addWidget(calculate);layout.addLayout(report_actions)
        self.target_preview_button=QPushButton('查看目标关卡');self.target_preview_button.setVisible(self.target_stage.currentData()is not None)
        self.target_preview_button.clicked.connect(lambda:self.open_calculation_target());report_actions.addWidget(self.target_preview_button)
        self.target_preview_status=QLabel();self.target_preview_status.hide();layout.addWidget(self.target_preview_status)
        self.token_comparison_button=QPushButton('比较召唤物模组升级（局外参考）')
        self.token_comparison_button.clicked.connect(self.show_token_module_comparison)
        layout.addWidget(self.token_comparison_button)
        self.token_budget_button=QPushButton('测算召唤物费用与配额（局外参考）')
        self.token_budget_button.clicked.connect(self.show_token_budget)
        layout.addWidget(self.token_budget_button)
        self.wang_resource_button=QPushButton('望S1/S2：核对卡片与跟子分池资源链')
        self.wang_resource_button.setVisible(False)
        self.wang_resource_button.clicked.connect(self.show_wang_resources)
        layout.addWidget(self.wang_resource_button)
        self.supplemental_token_module_button=QPushButton('令/麦哲伦：召唤物模组端点对照')
        self.supplemental_token_module_button.setVisible(False)
        self.supplemental_token_module_button.clicked.connect(self.show_supplemental_token_modules)
        layout.addWidget(self.supplemental_token_module_button)
        self.charge_timeline_button=QPushButton('机械师S3：比较冲锋时刻与观察窗口')
        self.charge_timeline_button.setEnabled(False)
        self.charge_timeline_button.clicked.connect(self.show_charge_timeline)
        layout.addWidget(self.charge_timeline_button)
        self.shield_timeline_button=QPushButton('机械师S2：比较破屏与爆炸时刻')
        self.shield_timeline_button.setEnabled(False)
        self.shield_timeline_button.clicked.connect(self.show_shield_timeline)
        layout.addWidget(self.shield_timeline_button)
        self.healing_budget_button=QPushButton('测算逐友方有效治疗与生命预算')
        self.healing_budget_button.setEnabled(False)
        self.healing_budget_button.clicked.connect(self.show_healing_budget)
        layout.addWidget(self.healing_budget_button)
        self.skill_upgrade_button=QPushButton('比较技能等级升级收益（同培养）')
        self.skill_upgrade_button.setEnabled(False)
        self.skill_upgrade_button.clicked.connect(self.show_skill_upgrades)
        layout.addWidget(self.skill_upgrade_button)
        self.enemy_comparison_button=QPushButton('比较固定关卡敌人与难度条件')
        self.enemy_comparison_button.setEnabled(False)
        self.enemy_comparison_button.clicked.connect(self.show_enemy_comparison)
        layout.addWidget(self.enemy_comparison_button)
        self.scenario_library_button=QPushButton('保存与比较局外情景')
        self.scenario_library_button.setEnabled(False)
        self.scenario_library_button.clicked.connect(self.show_scenario_library)
        layout.addWidget(self.scenario_library_button)
        self.supplemental_skill_button=QPushButton('补充干员本局属性与单次技能对照')
        self.supplemental_skill_button.clicked.connect(self.show_supplemental_skills)
        layout.addWidget(self.supplemental_skill_button)
        self.damage_budget_button=QPushButton('测算逐敌人有效伤害与溢出')
        self.damage_budget_button.setEnabled(False)
        self.damage_budget_button.clicked.connect(self.show_damage_budget)
        layout.addWidget(self.damage_budget_button)
        self.cultivation_comparison_button=QPushButton('比较等级、信赖、潜能与模组培养方案')
        self.cultivation_comparison_button.clicked.connect(self.show_cultivation_comparison)
        layout.addWidget(self.cultivation_comparison_button)
        tools_layout=QGridLayout()
        for index,button in enumerate((self.token_comparison_button,self.token_budget_button,
                self.charge_timeline_button,self.shield_timeline_button,self.healing_budget_button,
                self.skill_upgrade_button,self.enemy_comparison_button,self.scenario_library_button,
                self.supplemental_skill_button,self.damage_budget_button,self.cultivation_comparison_button,
                self.wang_resource_button,self.supplemental_token_module_button)):
            layout.removeWidget(button);tools_layout.addWidget(button,index//2,index%2)
        from rouge.ui.player_context import Fold
        tool_content=QWidget();tool_content.setLayout(tools_layout)
        self.damage_tools_fold=Fold('更多计算与比较',tool_content)
        from rouge.ui.mechanism_reading import MechanismTextBrowser
        self.damage_text = MechanismTextBrowser()
        self.damage_text.setReadOnly(True)
        self.damage_sections.currentIndexChanged.connect(lambda:self.damage_text.scrollToAnchor(self.damage_sections.currentData()or'mechanism-block-0'))
        layout.addWidget(self.damage_text,1)
        layout.addWidget(self.damage_tools_fold)
        self.raw_damage=QCheckBox('显示结构化计算数据（调试）')
        self.raw_damage.toggled.connect(self.render_damage)
        tools_layout.addWidget(self.raw_damage,7,0,1,2)
        self.damage_technical=QCheckBox('显示完整来源与计算说明')
        self.damage_technical.toggled.connect(self.render_damage);tools_layout.addWidget(self.damage_technical,8,0,1,2)
        label = QLabel('可调整等级进行模拟。精英阶段、信赖、潜能、模组和技能等级随已读培养更新；当前采用的条件见结果。')
        label.setWordWrap(True)
        form.addRow(label);form.addRow(self.damage_version_notice)
        self.deployment_elapsed.valueChanged.connect(lambda:self.calculate())
        self.healing_targets.valueChanged.connect(lambda:self.calculate())
        self.defense.valueChanged.connect(lambda:self.calculate())
        self.resistance.valueChanged.connect(lambda:self.calculate())
        self.charge_count.valueChanged.connect(lambda:self.calculate())
        self.shield_breaks.valueChanged.connect(lambda:self.calculate())
        self.shield_duration.valueChanged.connect(lambda:self.calculate())
        self.activation_count.valueChanged.connect(lambda:self.calculate())
        self.companion_attack.valueChanged.connect(lambda:self.calculate())
        self.stacks.valueChanged.connect(lambda:self.calculate())
        self.cooperative.toggled.connect(lambda:self.calculate())
        self.fragile.toggled.connect(lambda:self.calculate())
        self.shield_duration_known.toggled.connect(lambda:self.calculate())
        self._damage_ready = True
        return tab

    def show_selected_map_node_contents(self):
        """An explicit map action reads the latest selection, not the saved reading binding."""
        graph=self.map_view.graph or {};node_id=self.map_view.selected
        if self.map_view.reference_binding is not None and not self.map_reference_node_selected(node_id):return
        if type(node_id) is not str or not any(node.get('id')==node_id for node in graph.get('nodes',[])):
            self.node_catalog.status.setText('地图当前没有可查看的选中节点；请先选择地图位置。');return
        self.map_view.select_node(node_id)
        self.node_catalog.bind_current_node()
        self.workspace.setCurrentWidget(self.node_catalog)

    def show_fruit_marker_flow(self):
        from rouge.ui.fruit_marker_view import FruitMarkerPanel
        if self.fruit_marker_dialog is None:
            self.fruit_marker_dialog=FruitMarkerPanel(self)
            self.fruit_marker_dialog.nodePreviewRequested.connect(self.show_fruit_marker_declaration)
        self.fruit_marker_dialog.show()

    def show_fruit_marker_declaration(self,reference):
        # The marker tool owns a declared identity, without a verified map epoch.
        self.map_detail.setPlainText('局外声明节点引用\n地图：'+str(reference.get('map_id'))+
            '\n节点：'+str(reference.get('node_id'))+'\n实际地图绑定未核实；此引用不改变地图选择或本局状态。')
        self.workspace.setCurrentWidget(self.exploration_map_tab)

    def show_movement_sources(self):
        from rouge.ui.movement_source_view import MovementSourcePanel
        if self.movement_source_dialog is None:
            self.movement_source_dialog=MovementSourcePanel(self)
            self.movement_source_dialog.mapNodeSelected.connect(self.show_catalog_map_node)
            self.movement_source_dialog.catalogEventSelected.connect(self.show_source_catalog_event)
        cached=self.node_catalog.map_context
        live=bool(cached and not cached[3])
        self.movement_source_dialog.set_map_context(cached[0] if live else None,
            context=self.node_catalog.runtime_context if live else {},epoch=self.run.state['id'])
        self.movement_source_dialog.show()

    def show_charge_timeline(self):
        if not self.damage_result:return
        scenario=self.damage_result['scenario']
        if scenario['operator']!='mechanist' or scenario['skill']!=3:return
        from rouge.ui.charge_timeline_view import ChargeTimelineDialog
        previous=getattr(self,'charge_timeline_dialog',None)
        if previous is not None:previous.close();previous.deleteLater()
        dialog=ChargeTimelineDialog(scenario,self.damage_result['result']['estimate']['skill']['duration_seconds'],self)
        self.charge_timeline_dialog=dialog;dialog.show()

    def show_cultivation_comparison(self):
        from rouge.data_ref.catalog import CultivationInputError, operator_profiles
        from rouge.engine.cultivation_comparison import compare_cultivation,format_cultivation
        from rouge.ui.reference_dialog import ReferenceDialog
        from copy import deepcopy
        scenario=deepcopy(self.damage_result['scenario']) if self.damage_result else {
            'operator':self.operator.currentData(),'skill':self.skill.currentData() or 1,'skill_rank':7,
            'enemy_defense':self.defense.value(),'enemy_resistance':self.resistance.value()}
        profile = operator_profiles()[scenario['operator']]
        elite=scenario.get('elite',len(profile['phases'])-1)
        level = scenario.get('level')
        if level is None:
            level = profile['phases'][elite]['max_level']
        proposal={'name':'当前预览基准','elite':elite,'level':level,
            'trust':scenario.get('trust',100),'potential':scenario.get('potential',1),
            'module_id':scenario.get('module_id'),'module_level':scenario.get('module_level',0)}
        previous=getattr(self,'cultivation_comparison_dialog',None)
        if previous:previous.close()
        self.cultivation_comparison_dialog=ReferenceDialog('培养方案 · 属性与技能收益',
            '独立培养方案；第一项为差值基准，可添加不同等级、信赖、潜能和模组的完整方案。',
            {'proposals':[proposal]},lambda preview:compare_cultivation(scenario,preview),format_cultivation,
            [('name','方案'),('status','状态'),('attack','基础攻击'),('delta_attack','攻击差'),
             ('hp','基础生命'),('delta_hp','生命差'),('defense','基础防御'),
             ('window_damage','窗口伤害'),('delta_window_damage','伤害差')],self,input_errors=(CultivationInputError,))
        self.cultivation_comparison_dialog.show()

    def show_damage_budget(self):
        if not self.damage_result:return
        from rouge.engine.damage_budget import DamageBudgetInputError, damage_sources, damage_budget, format_damage_budget
        from rouge.engine.healing_budget import AmountInputError
        from rouge.engine.charge_timeline import DeclaredTimeError
        from rouge.ui.reference_dialog import ReferenceDialog
        from copy import deepcopy
        scenario=deepcopy(self.damage_result['scenario']);sources=damage_sources(self.damage_result['result'])
        if not sources:return
        previous=getattr(self,'damage_budget_dialog',None)
        if previous:previous.close()
        self.damage_budget_dialog=ReferenceDialog('逐敌人伤害 · 声明生命预算',
            '手动声明目标与事件；预算耗尽不代表实际击杀。可选source：'+ '；'.join(s['id']+'（'+s['name']+'）' for s in sources),
            {'targets':[{'id':'目标甲','hp':10000,'defense':scenario.get('enemy_defense',0),'resistance':scenario.get('enemy_resistance',0)}],
             'events':[{'at_seconds':0,'target':'目标甲','source':sources[0]['id']}]},
            lambda preview:damage_budget(scenario,preview),format_damage_budget,
            [('at_seconds','声明秒数'),('target','目标'),('source','分项'),('per_hit','潜在伤害'),
             ('effective_damage','有效伤害'),('overkill','溢出'),('hp_after','剩余预算')],self,input_errors=(DamageBudgetInputError, AmountInputError, DeclaredTimeError))
        self.damage_budget_dialog.show()

    def show_supplemental_skills(self):
        from rouge.engine.supplemental_skills import defaults,supplemental_profiles
        from rouge.ui.supplemental_run_view import SupplementalRunDialog
        profiles=supplemental_profiles()['operators'];identity=self.operator.currentData()
        if identity not in profiles:identity=next(iter(profiles))
        previous=getattr(self,'supplemental_skill_dialog',None)
        if previous:previous.close()
        preview=defaults(identity)
        if identity==self.operator.currentData():
            conditions=self.training_conditions()
            preview.update({key:conditions[key] for key in ('elite','level','trust','potential')})
            from rouge.data_ref.skill_cultivation import select_rank
            preview['skill_rank']=select_rank(operator_profiles()[identity],1,conditions['elite'],
                state=self.current_operator_state(),account=self.account_cache.view(identity))['rank']
            preview.update(enemy_defense=self.defense.value(),enemy_resistance=self.resistance.value())
        self.supplemental_skill_dialog=SupplementalRunDialog(preview,self.supplemental_run_environment,self)
        self.supplemental_skill_dialog.show()

    def show_scenario_library(self):
        if not self.damage_result:return
        from rouge.ui.scenario_library_view import ScenarioLibraryDialog
        previous=getattr(self,'scenario_library_dialog',None)
        if previous is not None:previous.close();previous.deleteLater()
        self.scenario_library_dialog=ScenarioLibraryDialog(self.damage_result['scenario'],
            self.account_cache.path.with_name('scenario-library.json'),self)
        self.scenario_library_dialog.show()

    def show_enemy_comparison(self):
        if not self.damage_result:return
        from rouge.ui.enemy_comparison_view import EnemyComparisonDialog
        previous=getattr(self,'enemy_comparison_dialog',None)
        if previous is not None:previous.close();previous.deleteLater()
        self.enemy_comparison_dialog=EnemyComparisonDialog(self.damage_result['scenario'],self)
        self.enemy_comparison_dialog.show()

    def show_skill_upgrades(self):
        if not self.damage_result:return
        from copy import deepcopy
        from rouge.engine.skill_upgrade_comparison import RankListError, compare_skill_upgrades, format_skill_upgrades
        from rouge.engine.damage import SkillSelectionError
        from rouge.ui.reference_dialog import ReferenceDialog
        scenario=deepcopy(self.damage_result['scenario'])
        previous=getattr(self,'skill_upgrade_dialog',None)
        if previous is not None:previous.close();previous.deleteLater()
        self.skill_upgrade_dialog=ReferenceDialog('技能等级 · 同培养收益对照',
            '选择要比较的公共等级1–7或专精8–10。只替换等级，账号和本局不变；不可测算的等级列出原因。',
            {'ranks':list(range(1,11))},lambda preview:compare_skill_upgrades(scenario,preview),format_skill_upgrades,
            [('label','等级'),('status','测算状态'),('duration_parameter','持续参数/秒'),('sp_cost_parameter','技力参数'),
             ('window_damage','窗口总伤'),('delta_window_damage','相对基准伤害'),('window_healing','窗口治疗'),('delta_window_healing','相对基准治疗')],self,input_errors=(RankListError, SkillSelectionError))
        self.skill_upgrade_dialog.show()

    def show_healing_budget(self):
        if not self.damage_result:return
        from copy import deepcopy
        from rouge.engine.healing_budget import healing_sources, _healing_budget, format_healing_budget, HealingBudgetInputError
        from rouge.engine.charge_timeline import DeclaredTimeError
        from rouge.ui.reference_dialog import ReferenceDialog
        scenario=deepcopy(self.damage_result['scenario'])
        sources=healing_sources(self.damage_result['result'])
        if not sources:return
        snapshot = sources, deepcopy(self.damage_result['result']['estimate']['notes'])
        previous=getattr(self,'healing_budget_dialog',None)
        if previous is not None:previous.close();previous.deleteLater()
        self.healing_budget_dialog=ReferenceDialog('逐友方有效治疗 · 局外生命预算',
            '下方友方生命是可修改的示例。events填写治疗heal（source选下方来源ID）或生命减少loss（amount填写减少量）；同刻按输入顺序。',
            {'recipients':[{'id':'示例友方','max_hp':3000,'hp':1000}],'events':[]},
            lambda preview:_healing_budget(scenario, preview, snapshot=snapshot),format_healing_budget,
            [('at_seconds','声明秒数'),('recipient','友方'),('kind','事件'),('hp_before','此前生命'),
             ('amount_reference','单次量'),('effective_healing','有效治疗'),('overhealing','过量治疗'),('hp_after','之后生命')],self,input_errors=(HealingBudgetInputError, DeclaredTimeError))
        self.healing_budget_dialog.show()

    def show_shield_timeline(self):
        if not self.damage_result:return
        from copy import deepcopy
        from rouge.ui.reference_dialog import ReferenceDialog
        from rouge.engine.shield_timeline import compare_shield_windows, format_shield_windows, ShieldTimelineInputError
        from rouge.engine.charge_timeline import DeclaredTimeError
        scenario=deepcopy(self.damage_result['scenario'])
        if scenario['operator']!='mechanist' or scenario['skill']!=2:return
        previous=getattr(self,'shield_timeline_dialog',None)
        if previous is not None:previous.close();previous.deleteLater()
        self.shield_timeline_dialog=ReferenceDialog('机械师S2 · 破屏与爆炸时刻',
            'source填owner（本体）或structure（结构体）；破屏与命中分别填写秒数。hit_seconds可为null。原表弹药不决定事件次数或结束时刻。',
            {'events':[],'windows_seconds':[0,5,20]},lambda preview:compare_shield_windows(scenario,preview),
            format_shield_windows,[('window_seconds','窗口/秒'),('declared_breaks','破屏'),('owner_hits','本体命中'),
                ('structure_hits','结构命中'),('explosion_damage_reference','爆炸条件伤害'),
                ('ordinary_damage_reference','普通攻击参考'),('conditional_damage_subtotal','条件小计')],self,input_errors=(ShieldTimelineInputError, DeclaredTimeError))
        self.shield_timeline_dialog.show()

    def show_token_budget(self):
        op=self.operator.currentData()
        if op not in catalog()['operators'] or not catalog()['operators'][op].get('tokens'):
            self.show_damage_text('当前干员没有已接入的独立召唤物配额资料。');return
        from rouge.ui.token_budget_view import TokenBudgetDialog
        previous=getattr(self,'token_budget_dialog',None)
        if previous is not None:previous.close();previous.deleteLater()
        self.token_budget_dialog=TokenBudgetDialog(op,self.training_conditions(),self)
        self.token_budget_dialog.show()

    def show_supplemental_token_modules(self):
        owner=self.operator.currentData()
        if owner not in ('char_2023_ling','char_248_mgllan'):return
        from rouge.ui.p2_supplemental_token_module_view import SupplementalTokenModuleDialog
        previous=getattr(self,'supplemental_token_module_dialog',None)
        if previous:previous.close()
        self.supplemental_token_module_dialog=SupplementalTokenModuleDialog(owner,self.training_conditions(),self)
        self.supplemental_token_module_dialog.show()

    def show_wang_resources(self):
        if self.operator.currentData()!='char_2027_wang' or self.skill.currentData() not in (1,2):
            self.show_damage_text('分池资源链仅覆盖望S1/S2的固定来源；其它来源保持未知。');return
        from rouge.ui.p2_wang_resource_view import WangResourceLedgerDialog
        previous=getattr(self,'wang_resource_dialog',None)
        if previous is not None:previous.close();previous.deleteLater()
        self.wang_resource_dialog=WangResourceLedgerDialog(self.training_conditions(),self,
            skill=self.skill.currentData(),rank=self.skill_rank_value())
        self.wang_resource_dialog.show()

    def show_token_module_comparison(self):
        from rouge.engine.token_module_comparison import compare_token_module
        op=self.operator.currentData();profile=catalog()['operators'][op]
        if not profile.get('tokens'):return
        training=self.training_conditions()
        previous=getattr(self,'token_comparison_dialog',None)
        if previous is not None:previous.close();previous.deleteLater()
        dialog=QDialog(self);dialog.setWindowTitle('召唤物模组升级参考（局外对照）')
        dialog.resize(950,600);layout=QVBoxLayout(dialog)
        label=QLabel(profile['name']+' · 同一培养条件：精英'+str(training['elite'])+' / 等级'+str(training['level'])+'。所选模组仅作升级模拟，不改变账号培养或本局记录。')
        label.setWordWrap(True);layout.addWidget(label)
        selector=QComboBox();selector.addItem('仅查看独立实体培养基础',None)
        for module in profile['modules']:selector.addItem(module['name']+'（模拟升级）',module['id'])
        layout.addWidget(selector)
        table=QTableWidget();table.setColumnCount(6)
        table.setHorizontalHeaderLabels(['独立实体 / 参数','无模组基础','模组1级','模组2级','模组3级','范围'])
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);layout.addWidget(table)
        notice=QLabel();notice.setWordWrap(True);layout.addWidget(notice)
        def refresh():
            try:result=compare_token_module(op,training,selector.currentData())
            except (ValueError,KeyError) as error:
                table.setRowCount(0);notice.setText(str(error));dialog.comparison_result=None;return
            dialog.comparison_result=result;fields=(('hp','生命'),('attack','攻击'),('defense','防御'),
                ('resistance','法抗'),('deployment_cost','部署费用'),('interval','基础攻击间隔/秒'),
                ('held_limit','库存上限'),('concurrent_limit','每类在场上限'))
            table.setRowCount(len(result['tokens'])*len(fields))
            row=0
            for token in result['tokens']:
                for key,title in fields:
                    table.setItem(row,0,QTableWidgetItem(token['name']+' / '+title))
                    for column in range(1,5):
                        stage=next((s for s in token['stages'] if s['module_level']==column-1),None)
                        value=stage['values'].get(key) if stage else None
                        text=(format(value,'.6g') if value is not None else '未解锁' if stage and stage['state']=='locked' else '未确认' if stage else '未选择')
                        if stage and key in stage['differences']:text+=' ('+format(stage['differences'][key],'+.6g')+')'
                        table.setItem(row,column,QTableWidgetItem(text))
                    table.setItem(row,5,QTableWidgetItem('已核验片段；实际在场未知' if key in ('held_limit','concurrent_limit') else '独立培养 / 已核验模组片段'))
                    row+=1
            table.resizeColumnsToContents();notice.setText('\n'.join(result['notes']))
        selector.currentIndexChanged.connect(refresh)
        chosen=selector.findData(training.get('module_id'))
        if chosen<=0 and profile['modules']:chosen=1
        selector.setCurrentIndex(max(0,chosen));refresh()
        dialog.module_selector=selector;dialog.comparison_table=table
        self.token_comparison_dialog=dialog;dialog.show()

    def update_base_attack(self):
        if not hasattr(self,'attack'):return
        from rouge.data_ref.catalog import operator_attributes
        values=operator_attributes(self.operator.currentData(),**self.training_conditions())
        attack = values["attack"]
        self.attack.setText(f'{attack:g}（自动计算）' if attack is not None else '待确认')

    def update_skill_options(self):
        from rouge.engine.reporting import has_healing
        if not hasattr(self,'cooperative'):
            return
        op,skill = self.operator.currentData(), self.skill.currentData()
        profile=operator_profiles().get(op) or {'skills':[]}
        self.update_skill_rank_source()
        current=profile['skills'][skill-1]['levels'][self.skill_rank_value()-1] if skill else {}
        self.skill_picture.set_subject('skill',profile['skills'][skill-1]['id'],current['name']) if skill else self.skill_picture.set_subject(None,None,'')
        implemented=op in catalog()['operators']
        self.wang_resource_button.setVisible(op=='char_2027_wang' and skill in (1,2))
        self.supplemental_token_module_button.setVisible(op in ('char_2023_ling','char_248_mgllan'))
        healer=implemented and has_healing(op,skill)
        conditions=[(self.deployment_elapsed,op=='silverash' and self.training_conditions()['elite']==2),
                    (self.healing_targets,healer),
                    (self.continuous_attacks,implemented and current.get('sp_type') in ('INCREASE_WHEN_ATTACK','INCREASE_WITH_TIME')),
                    (self.cooperative,op=='silverash' and skill==3),
                    (self.fragile,op=='silverash' and skill==3),
                    (self.charge_count,op=='mechanist' and skill==3),
                    (self.shield_breaks,op=='mechanist' and skill==2),
                    (self.mechanist_reference_tools,op=='mechanist' and skill==2),
                    (self.shield_duration,op=='mechanist' and skill==2),
                    *[(w,op=='silverash' and skill==2) for w in (self.activation_count,self.companion_attack,self.stacks)]]
        for widget,visible in conditions:self.damage_form.setRowVisible(widget,visible)
        for owner,key,skills,widget in self.model_option_widgets:
            visible=owner==op and skill in skills
            if key=='healing_target_hp_ratio':
                from rouge.data_ref.susuro_healing import selected_trait
                visible=visible and selected_trait(profile,{'operator':op,**self.training_conditions()}) is not None
            if key=='guardian_healing_target_hp_ratio':
                from rouge.data_ref.guardian_healing import selected_trait as selected_guardian_trait
                visible=visible and selected_guardian_trait(profile,{'operator':op,**self.training_conditions()}) is not None
            if owner=='mechanist' and key=='mechanist_module_static_reference':
                from rouge.engine.mechanist_module_reference import qualification
                visible=visible and qualification({'operator':op,'skill':skill,**self.training_conditions()})['qualified']
                widget.setToolTip('默认关闭。仅按已封存版本计算本体伤害包；在局外情景JSON声明当前目标由谁阻挡。实际阻挡、来源存续、碰撞和完整总量未知。一级原件只开放第一技能。')
            if owner=='char_133_mm' and key=='mei_module_static_reference':
                from rouge.engine.mei_module_static_reference import qualification
                visible=visible and qualification({'operator':op,'skill':skill,**self.training_conditions()})['qualified']
                widget.setToolTip('默认关闭。仅当前 MAR-X 精二40级及以上可选；局外 JSON 声明目标当前是否满足 FLY_ONLY。基础敌人飞行分类不代替当前状态，实际附着、攻击时钟与完整总量未知。')
            if owner=='char_4202_haruka' and key=='haruka_module_target_static_reference':
                from rouge.data_ref.haruka_target_static_reference import qualification
                visible=visible and qualification({'operator':op,'skill':skill,**self.training_conditions()})['qualified']
                widget.setToolTip('默认关闭。明确采用封存原件的满额潜在治疗人数和S2合成规则；沿用受疗人数声明，实际获取、回调和完整总量未知。')
            self.damage_form.setRowVisible(widget,visible)
            if owner==op=='char_110_deepcl' and key=='summon_count':
                from rouge.engine.summons import token_concurrent_limit
                cap=token_concurrent_limit(profile,{'operator':op,**self.training_conditions()},'token_10001_deepcl_tentac')
                widget.blockSignals(True)
                widget.setMaximum(cap if cap is not None else 4)
                widget.blockSignals(False)
                widget.setToolTip(f'当前培养/模组的触手在场上限：{cap if cap is not None else "未核验"}；仅作局外数量假设，仍受关卡部署位和库存约束。')
        self.update_condition_cultivation_explanations(op,skill)
        self.healing_targets.blockSignals(True)
        if op=='char_4202_haruka' and skill:
            from rouge.data_ref.haruka_healing_reference import conditional_input_limit
            limit=conditional_input_limit(profile,{'operator':op,**self.training_conditions(),
                'skill_rank':self.skill_rank_value()},current)
            tooltip='按当前培养和原表特性/技能参数声明满额潜在受疗数；可明确选择已封存BLS-Y静态组合参考，实际友方获取和完整总量未知。默认继续保留独立来源与额外组合份额。'
        else:
            limit=100 if (op=='char_1037_amiya3' and skill==1) or (op=='kaltsit' and skill==2) else (
                2 if (op=='char_2025_shu' and skill==2) or (op=='kaltsit' and skill==3) else 1)
            tooltip=''
        self.healing_targets.setMaximum(limit)
        self.healing_targets.setToolTip(tooltip)
        self.healing_targets.blockSignals(False)
        known=self.current_operator_state().get('skill_ranks',{})
        if skill is None:
            self.rank.setText('无可用技能')
            self.calculate()
            return
        from rouge.data_ref.skill_cultivation import rank_label
        self.rank.setText(rank_label(self.skill_rank_selection()))
        self.calculate()

    def update_condition_cultivation_explanations(self,op,skill):
        from rouge.engine.condition_cultivation import TARGET_OPERATORS,TARGET_FIELDS,explanations,format_explanation
        self.condition_cultivation_rows=[]
        self.condition_cultivation_explanation.setText('')
        self.damage_form.setRowVisible(self.condition_cultivation_explanation,False)
        if op not in TARGET_OPERATORS or not skill:return
        profile=catalog()['operators'].get(op)
        if profile is None:return
        values={key:widget.isChecked() if isinstance(widget,QCheckBox) else widget.value()
                for owner,key,skills,widget in self.model_option_widgets
                if owner==op and skill in skills and key in TARGET_FIELDS}
        rows=explanations(profile,{'operator':op,'skill':skill,**self.training_conditions()},
                          state=self.current_operator_state(),level_override=self.level_override,values=values)
        self.condition_cultivation_rows=rows
        text={row['field']:format_explanation(row) for row in rows}
        self.condition_cultivation_explanation.setText('\n\n'.join(text.values()))
        self.damage_form.setRowVisible(self.condition_cultivation_explanation,bool(rows))
        for owner,key,skills,widget in self.model_option_widgets:
            if owner==op and skill in skills and key in text:widget.setToolTip(text[key])

    def filter_relics(self, text):
        for i in range(self.relic_list.count()):
            item = self.relic_list.item(i)
            item.setHidden(text not in item.text())

    def sync_scenario_previews(self,op,skill):
        """Keep both temporary editors bound to an implemented owner/skill."""
        key=(op,skill) if op in catalog()['operators'] and skill is not None else None
        if key!=self.timing_preview_key:
            if self.timing_preview_key is not None:
                self.timing_previews[self.timing_preview_key]=self.timing_scenario.toPlainText()
                self.relic_context_previews[self.timing_preview_key]=self.relic_context.toPlainText()
            for widget,previews in ((self.timing_scenario,self.timing_previews),
                                    (self.relic_context,self.relic_context_previews)):
                blocked=widget.blockSignals(True)
                widget.setPlainText(previews.get(key,'') if key is not None else '')
                widget.blockSignals(blocked)
            self.timing_preview_key=key
        self.timing_scenario.setEnabled(key is not None)
        self.relic_context.setEnabled(key is not None)

    def sync_player_tools(self,op,skill):
        self.charge_timeline_button.setVisible(op=='mechanist'and skill==3)
        self.shield_timeline_button.setVisible(op=='mechanist'and skill==2)
        self.damage_form.setRowVisible(self.mechanist_reference_tools,op=='mechanist'and skill==2)
        tokens=bool(catalog()['operators'].get(op,{}).get('tokens'))
        self.token_comparison_button.setVisible(tokens);self.token_budget_button.setVisible(tokens)
