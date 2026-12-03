from rouge.core.formatting import metric, section


def river_reference_sections(reference):
    """Render held-relic facts without scheduling extra combat damage."""
    branches = reference["branches"]
    blocks = []
    for key in ("dark", "fire", "sanity", "water"):
        branch = branches[key]
        name = branch["name"]
        rows = [metric("burst_factor", name + "瞬时爆发倍率", branch["burst_damage_scale"], "倍")]
        notes = {
            "dark": [
                "该次凋亡爆发结束后，额外减攻结束。",
                "其他相同减攻效果同时存在时，不能默认将倍率重复相乘。",
            ],
            "fire": [
                "该次灼燃爆发结束后，额外法抗减算结束。",
                "与其他减法抗效果的组合需分别核对，不能默认全部累加。",
            ],
            "sanity": ["该次神经爆发结束后，本次追加持续伤害结束。", "不默认重复叠加额外持续伤害。"],
            "water": [
                "十次伤害结束后防御减算继续；侵蚀爆发结束不会移除它。",
                "每次已确认产生的效果分别计算减防，未知次数不默认叠加。",
            ],
        }[key]
        if key == "dark":
            rows.append(
                metric(
                    "enemy_attack_factor",
                    "爆发期目标攻击最终倍率",
                    branch["modifiers"]["enemy_atk_final_scaler"],
                    "倍",
                )
            )
        elif key == "fire":
            rows.append(
                metric(
                    "enemy_mr_addition", "爆发期目标额外法抗变化", branch["modifiers"]["enemy_mr_addition"]
                )
            )
        else:
            dtype = "元素" if key == "sanity" else "物理"
            rows.extend(
                [
                    metric("pulse_raw", "单跳原始" + dtype + "伤害", branch["raw_pulse_damage"]),
                    metric("period", "追加伤害间隔参考", branch["period_seconds"], "秒"),
                ]
            )
            if key == "sanity":
                rows.append(metric("first_wait", "创建后首个完整等待间隔", branch["period_seconds"], "秒"))
                notes.append(
                    "每一次追加触发都需目标仍有神经爆发麻痹；状态未确认时保留未知，不按爆发次数默认生成追加伤害。"
                )
            else:
                rows.extend(
                    [
                        metric(
                            "maximum_pulses",
                            "每次效果最大追加伤害次数",
                            branch["maximum_trigger_count"],
                            "次",
                        ),
                        metric(
                            "enemy_def_addition",
                            "每次持续效果额外防御变化",
                            branch["modifiers"]["enemy_def_addition"],
                        ),
                    ]
                )
                notes.append(
                    "首跳不等待完整间隔，在下一次可执行的目标更新触发；是否在爆发当帧触发尚未确认。第十跳包含在十次伤害内。"
                )
                notes.append(
                    "每次目标更新最多执行一次，不追赶补跳；0.03秒是原始间隔参数，不保证实际每0.03秒造成伤害。"
                )
            notes.append(
                "这里展示目标减伤和伤害修饰前的原始量，未排程追加伤害，也未将其加入当前总伤或每秒伤害。"
            )
        blocks.append(section("river_" + key, "河谷祭祈 · " + name + "机制资料", rows, notes))
    blocks.append(
        section(
            "river_limits",
            "河谷祭祈 · 已知边界与待确认",
            notes=[
                "以上是已核对的四元素效果资料，不能作为常驻干员属性加成。",
                "爆发产生、伤害触发和爆发结束的先后，以及每跳目标是否满足条件，无法由培养或藏品页面确定。实际追加跳数与完整总伤仍未知。",
                "没有默认目标处于麻痹，也不默认追加伤害在爆发当帧开始。",
                "未发现河谷能独立加快元素爆发冷却的依据，本应用不另加冷却加速。",
                "客户端热更新版本是否改变这些效果尚未核验。所有输出只作局外参考，不采集实战站位或要求补填战斗事件。",
                "来源：" + reference["source"]["topic_url"],
            ],
        )
    )
    return blocks


def chen_motion_reference_sections(scenario):
    """Expose original motion facts, keeping them outside numeric scheduling."""
    from rouge.data_ref.chen_motion_reference import chen_motion_reference

    reference = chen_motion_reference(scenario)
    if reference is None:
        return []
    blocks = []
    for face in ("Front", "Back"):
        motions = [r for r in reference["motions"] if r["orientation"] == face]
        if not motions:
            continue
        rows = []
        notes = [
            "这些是原版资源中的独立动作条目；排列便于查看，不代表实际执行顺序、循环次数或当前皮肤动作选择。",
            "每个事件的偏移以该动作资源自身起点为0；不是技能开启后的实际命中或碰撞时刻。",
            "原始秒数和浮点帧保留原值；30帧/秒归一化仅处理资源表示误差，不证明游戏帧取整或客户端相位。",
            "参考只改变资料展示，不排程多事件伤害，不替换攻击模板，也不将动作长度相加作为技能持续时间。",
        ]
        for index, motion in enumerate(motions):
            prefix = "motion_" + str(index)
            duration = motion["duration"]
            label = motion["label"]
            rows.extend(
                [
                    metric(
                        prefix + "_duration", label + " · 资源时长", repr(duration["seconds"]), "秒（原值）"
                    ),
                    metric(
                        prefix + "_raw_frames",
                        label + " · 原始浮点帧",
                        repr(duration["raw_frames_30hz"]),
                        "帧",
                    ),
                    metric(
                        prefix + "_strict_ceil",
                        label + " · 严格向上取整帧",
                        duration["strict_ceil_frames_30hz"],
                        "帧",
                    ),
                    metric(
                        prefix + "_normalized", label + " · 归一化参考帧", duration["ceil_frames_30hz"], "帧"
                    ),
                    metric(prefix + "_events", label + " · 命名事件数量", len(motion["events"]), "个"),
                ]
            )
            for event_index, event in enumerate(motion["events"]):
                event_prefix = prefix + "_event_" + str(event_index)
                event_label = label + " · 第" + str(event_index + 1) + "个命名事件"
                rows.extend(
                    [
                        metric(
                            event_prefix + "_seconds",
                            event_label + " · 原始偏移",
                            repr(event["seconds"]),
                            "秒（动作内）",
                        ),
                        metric(
                            event_prefix + "_raw_frames",
                            event_label + " · 原始浮点帧",
                            repr(event["raw_frames_30hz"]),
                            "帧",
                        ),
                        metric(
                            event_prefix + "_strict_ceil",
                            event_label + " · 严格向上取整帧",
                            event["strict_ceil_frames_30hz"],
                            "帧",
                        ),
                        metric(
                            event_prefix + "_normalized",
                            event_label + " · 归一化参考偏移",
                            event["ceil_frames_30hz"],
                            "帧",
                        ),
                    ]
                )
                notes.append(event_label + "名称：" + event["name"] + "；原名不等于已核验的实际伤害绑定。")
            notes.append(
                label
                + "资源动作原名："
                + motion["animation"]
                + "；来源："
                + motion["source"]["url"]
                + "；资源SHA-256："
                + motion["source"]["sha256"]
            )
        rows.extend(
            [
                metric("actual_damage", "实际命中时刻", None, "秒"),
                metric("actual_end", "实际技能结束时刻", None, "秒"),
            ]
        )
        if reference["skill"] == 2:
            rows.extend(
                [
                    metric("slash_end", "实际斩击结束时刻", None, "秒"),
                    metric("strengthening_start", "实际强化起点", None, "秒"),
                ]
            )
            notes.append("普攻动作仅列资源参照，未证明它用于斩击后强化；消失动作长度不等于斩击持续时间。")
        elif reference["skill"] == 3:
            rows.append(metric("wave_collision", "实际剑气碰撞时刻", None, "秒"))
            notes.append("循环动作的三个命名事件不补齐剑气碰撞、开启交接、实际循环次数或结束时刻。")
        else:
            notes.append("循环动作的两个命名事件仅列原始偏移，未绑定实际两段伤害或开启、结束交接。")
        blocks.append(
            section(
                "chen_motion_" + face.lower(),
                "陈 · 原版阶段资料 · " + {"Front": "正面", "Back": "背面"}[face],
                rows,
                notes,
            )
        )
    return blocks


def add_attack_references(result, sections):
    drone = result.get("drone_trait_reference")
    if drone:
        params = drone["parameters"]
        sections.append(
            section(
                "drone_trait",
                "浮游单元 · 模组特性参数",
                [
                    metric("initial", "初始攻击倍率参数", params["init_atk_scale"] * 100, "%"),
                    metric("increment", "每层增长参数", params["delta_atk_scale"] * 100, "%"),
                    metric("maximum", "基础倍率上限参数", params["max_atk_scale"] * 100, "%"),
                    metric("stacks", "最大层数参数", params["max_stack_cnt"], "层"),
                ],
                ["仅更新已有暖机参考的直接数据参数；实际独立单元时钟、重选目标重置与当前热更新仍未核验。"],
            )
        )
    amiya_continuous = result.get("amiya_continuous_reference")
    if amiya_continuous:
        clock = amiya_continuous["parameter_clock_reference"]
        sections.append(
            section(
                "amiya_continuous",
                "术师阿米娅S1 · 受限连续时序参考",
                [
                    metric("per_hit", "单次攻击伤害条件参考", amiya_continuous["per_hit_damage_reference"]),
                    metric("window_reference", "连续供靶窗口伤害参数参考", clock["window_damage"]),
                    metric("cast_reference", "连续供靶单次伤害参数参考", clock["total_damage"]),
                    metric("recharge_reference", "旧连续供靶充能参数参考", clock["recharge_seconds"], "秒"),
                    metric(
                        "natural_reference",
                        "无攻击回技力的自然充能参数参考",
                        amiya_continuous["natural_only_recharge_seconds_reference"],
                        "秒",
                    ),
                    metric("actual_recharge", "实际结束后充能", None, "秒"),
                ],
                [
                    "间隔算例中的合成时刻不证明实际首击、供靶获取、命中或回技力；有限正约束下的伤害及实际回转未知。",
                    "空范围只排除当前敌人的数学来源；自然SP参数不证明没有其它游戏目标或来源。",
                    "施放后的生命周期/范围不重写原施放前初动约定；旧数值只保留条件参数，未作minlife或均匀比例裁剪。",
                ],
            )
        )
    terminal = result.get("gnosis_terminal_reference")
    if terminal:
        sections.append(
            section(
                "gnosis_terminal",
                "失温症 · 终结条件参考",
                [
                    metric("nominal_end", "技能持续参数", terminal["nominal_skill_end_seconds"], "秒"),
                    metric(
                        "conditional_damage",
                        "冻结终结单次伤害条件参考",
                        terminal["conditional_terminal_damage"],
                    ),
                    metric("actual_end", "实际结束当帧", None, "帧"),
                ],
                [
                    "目标在名义结束前消失时不生成终结来源；同帧消失顺序未核验时完整伤害未知。",
                    "实际结束相位、冻结移除顺序及离开范围的后续适用性尚未核验。",
                ],
            )
        )
    haruka = result.get("haruka_healing_reference")
    if haruka:
        rows = [
            metric(
                "trait_base", "当前特性治疗人数参数", haruka["selected_trait_target_limit_parameter"], "名"
            ),
            metric("skill_add", "当前技能增加人数参数", haruka["skill_target_add_parameter"], "名"),
            metric("combined", "人数相加条件参考", haruka["conditional_target_limit_reference"], "名"),
            metric("modeled", "当前预览建模人数范围", haruka["modeled_target_limit_reference"], "名"),
            metric("declared", "声明满额潜在受疗人数", haruka["declared_healing_targets"], "名"),
            metric("actual_targets", "实际同时受疗人数", None, "名"),
        ]
        if haruka["additional_conditional_targets"]:
            external_window = result["external_event_reference"]["window_reference"]
            for i, c in enumerate(external_window["conditional_components"]):
                if c["name"] not in (
                    "护佑者额外目标治疗（组合待核验）",
                    "额外目标治疗衍生伤害（组合待核验）",
                ):
                    continue
                rows.append(
                    metric(
                        "additional_" + str(i),
                        "观察窗口" + c["name"] + "条件总量",
                        c["total"],
                        "治疗（最终受疗倍率前）" if c["damage_type"] == "healing" else "伤害",
                    )
                )
        selected = result.get("haruka_module_target_static_reference")
        if selected:
            body = selected["packets"][0]
            rows += [
                metric(
                    "native_cap", "明确选择的静态治疗人数上限", selected["selector_limit_reference"], "名"
                ),
                metric("body_per_hit", "单名受疗治疗条件参考", body["per_recipient_heal_reference"]),
                metric("body_heal_count", "出手预览受疗份数", body["modeled_recipient_heal_count"], "份"),
                metric(
                    "body_conditional_total", "观察窗口普通治疗条件小计", body["conditional_window_subtotal"]
                ),
            ]
            if len(selected["packets"]) > 1:
                rows.append(
                    metric(
                        "derived_conditional_total",
                        "邻接条件下治疗衍生伤害小计",
                        selected["packets"][1]["conditional_window_subtotal"],
                    )
                )
            sections.append(section("haruka_healing", "遥 · 满额潜在治疗参考", rows, selected["notes"]))
        else:
            sections.append(
                section(
                    "haruka_healing",
                    "遥 · 满额潜在治疗参考",
                    rows,
                    [
                        "普通治疗沿用既有动作参考和明确的特性人数参数；实际友方获取时刻、模组附着及当前客户端尚未核验。",
                        "特性人数与当前技能增加人数保留独立来源；人数相加只列条件参数，超出已建模范围的份额及其派生伤害不并入已计小计。",
                    ],
                )
            )
    shield = result.get("shield_break_reference")
    if shield:
        rows = [
            metric("count", "声明本次总破屏次数", shield["hits_requested"], "次"),
            metric("per_hit", "破屏单次法伤条件参考", shield["per_hit_damage_reference"]),
            metric("declared", "给定总次数条件伤害参考", shield["declared_count_damage_reference"]),
            metric("ammo", "原表弹药数量参数", shield["nominal_ammunition_parameter"], "发"),
            metric(
                "ammo_spent",
                "给定破屏无补弹耗弹参考",
                shield["ammunition_budget_reference"]["ammunition_consumed_reference"],
                "发",
            ),
            metric(
                "ammo_left",
                "给定破屏无补弹剩余参考",
                shield["ammunition_budget_reference"]["ammunition_remaining_reference"],
                "发",
            ),
            metric(
                "shield_refills",
                "给定破屏再次屏障参考",
                shield["ammunition_budget_reference"]["barrier_replenishments_reference"],
                "次",
            ),
            metric(
                "manual_duration", "手动结束时间条件参数", shield["manual_duration_parameter_seconds"], "秒"
            ),
            metric("break_times", "实际破屏/爆炸时刻", None, "秒"),
            metric("actual_end", "实际结束时刻", None, "秒"),
        ]
        sections.append(
            section(
                "shield_break",
                "协防术式 · 破屏条件来源待核验",
                rows,
                [
                    "总次数不证明当前窗口内的事件数量；零观察窗口和当前敌人0秒生命周期不产生实际伤害。",
                    "本体与结构性原理共用补盾弹匣，初始屏障不耗弹；预算同时假定技能主buff仍生效、所属skill ability的isAffecting计数门成立，后者不能由主buff存在推导；余量为正时破屏先耗1发再获得屏障。限定无补弹与容量变化，耗尽不推定结束帧。",
                    "普通攻击沿用既有手动结束参数参考，未并入未定位的爆炸来源。",
                ],
            )
        )
    external = result.get("external_event_reference")
    if external:
        rows = [
            metric(
                "source_" + str(i),
                c["name"] + "条件总量",
                c["total"],
                "治疗" if c["damage_type"] == "healing" else "伤害",
            )
            for i, c in enumerate(external["conditional_components"])
        ]
        rows += [
            metric("parameter_" + str(i), label, value, unit)
            for i, (label, value, unit) in enumerate(external["parameter_rows"])
        ]
        rows.append(metric("events", "实际事件时刻", None, "秒"))
        sections.append(section("external_events", "独立条件来源 · 事件时钟待核验", rows, external["notes"]))
    unbound = result.get("unbound_cast_reference")
    if unbound:
        rows = [
            metric(
                "source_" + str(i),
                c["name"] + "条件总量",
                c["total"],
                "治疗" if c["damage_type"] == "healing" else "伤害",
            )
            for i, c in enumerate(unbound["conditional_components"])
        ]
        rows += [
            metric("parameter_" + str(i), label, value, unit)
            for i, (label, value, unit) in enumerate(unbound["parameter_rows"])
        ]
        rows.append(metric("hits", "实际命中时刻", None, "秒"))
        sections.append(
            section(
                "unbound_cast",
                "多段技能 · 实际时钟待核验",
                rows,
                unbound["notes"]
                + [
                    "条件总量保留当前培养和情景倍率；未排程来源不代表观察窗口、完整阶段或本轮周期输出。",
                    "本体供靶或打断区间不证明独立弹道/接触范围；零窗口或当前敌人0秒生命周期不产生对它的实际输出。",
                ],
            )
        )


def add_phase_references(result, sections, scenario):
    amiya_phase = result.get("amiya_phase_reference")
    if amiya_phase:
        isolated = amiya_phase["isolated_attack_phase_reference"]
        rows = [
            metric(
                "duration", "原表技能持续参数", amiya_phase["nominal_skill_duration_parameter_seconds"], "秒"
            ),
            metric("attack", "后续攻击力条件参考", amiya_phase["strengthened_attack_reference"]),
            metric("hits", "孤立攻击阶段次数参考", isolated["conditional_hits"], "次"),
            metric("damage", "孤立攻击阶段伤害参考", isolated["conditional_damage"]),
            metric("start", "实际后续攻击阶段起点", None, "秒"),
            metric("end", "实际技能结束时刻", None, "秒"),
        ]
        notes = [
            "孤立阶段沿用既有攻击参数和情景；原表持续参数不证明开启或斩击结束后另有该段时长。",
            "孤立攻击的相对时刻不代表技能开启后的实际命中时刻，完整输出和结束保持未知。",
        ]
        if amiya_phase["kind"] == "tactical_slashes":
            rows.append(metric("slash_end", "实际斩击结束时刻", None, "秒"))
            title = "影霄·绝影 · 斩击与后续参考"
            notes.append(
                "立即寻找目标不证明十次同帧命中；声明击倒只保留既有后续加攻条件参考，不推算击倒先后。"
            )
        else:
            rows[0:0] = [
                metric("opening_damage", "立即开启单击伤害条件参考", amiya_phase["opening_damage_reference"]),
                metric(
                    "opening_healing",
                    "开启伤害派生治疗条件参考",
                    amiya_phase["opening_healing_reference"],
                    "治疗",
                ),
            ]
            title = "慈悲愿景 · 开启与后续参考"
            notes.append(
                "开启来源保留原描述立刻一次的既有参数算术，单击数额不代表实机命中证明；零观察窗口不计开启及派生治疗。"
            )
            notes.append("开启伤害、命中加攻和派生治疗的实际链顺序未知；完整直接治疗随后续伤害保持未知。")
        sections.append(section("amiya_phase", title, rows, notes))
    sections.extend(chen_motion_reference_sections(scenario))
    chen_phase = result.get("chen_phase_reference")
    if chen_phase and chen_phase["kind"] == "post_slash_strengthening":
        isolated = chen_phase["isolated_attack_phase_reference"]
        sections.append(
            section(
                "chen_strengthening",
                "绝影 · 孤立强化阶段参考",
                [
                    metric(
                        "duration",
                        "斩击后强化持续参数",
                        chen_phase["strengthening_duration_parameter_seconds"],
                        "秒",
                    ),
                    metric("attack", "强化攻击力参考", chen_phase["strengthened_attack_reference"]),
                    metric("hits", "孤立强化阶段攻击次数参考", isolated["conditional_hits"], "次"),
                    metric("damage", "孤立强化阶段伤害参考", isolated["conditional_damage"]),
                    metric("slash_end", "实际斩击结束时刻", None, "秒"),
                    metric("start", "实际强化起点", None, "秒"),
                ],
                [
                    "孤立阶段沿用既有普通攻击参考；其相对时刻不代表技能开启后的绝对命中时刻。",
                    "6秒参数不包括未绑定的斩击阶段，不能证明完整技能结束、结束后充能或本轮周期。",
                ],
            )
        )
    if chen_phase and chen_phase["kind"] == "swordwave":
        wave = chen_phase["conditional_components"][0]
        sections.append(
            section(
                "chen_swordwave",
                "天喟 · 剑气碰撞待核验",
                [
                    metric("hp", "声明目标当前生命", chen_phase["declared_current_hp"], "生命"),
                    metric("ratio", "当前生命伤害比例参数", chen_phase["hp_ratio_parameter"] * 100, "%"),
                    metric(
                        "minimum", "攻击力保底倍率参数", chen_phase["minimum_attack_scale_parameter"], "倍"
                    ),
                    metric("damage", "剑气单次伤害条件参考", wave["per_hit"]),
                    metric(
                        "body_duration",
                        "本体技能持续参数",
                        chen_phase["body_duration_parameter_seconds"],
                        "秒",
                    ),
                    metric("collision", "实际剑气碰撞时刻", None, "秒"),
                ],
                [
                    "剑气取声明当前生命比例与攻击力保底的较大值；实际碰撞时生命、路径和独立时钟尚未绑定。",
                    "已建模本体三连保留原有时钟小计；完整窗口、阶段和周期伤害不合入未排程剑气。",
                    "本体供靶或打断区间不证明剑气路径覆盖；零窗口或当前目标0秒生命周期没有对它的实际输出。",
                ],
            )
        )
    sbell = result.get("sbell_instant_reference")
    if sbell:
        sections.append(
            section(
                "sbell_instant",
                "铃音吹雪 · 立即来源与结束待核验",
                [
                    metric("per_hit", "立即伤害单次条件参考", sbell["per_hit_damage_reference"]),
                    metric("scale", "立即伤害倍率参数", sbell["attack_scale_parameter"], "倍"),
                    metric("charges", "可充能次数参数", sbell["charge_count_parameter"], "次"),
                    metric("end", "实际技能结束时刻", None, "秒"),
                ],
                [
                    "原描述立即伤害保留既有参数来源；零观察窗口没有伤害，正观察窗口不被0秒结束参考覆盖。",
                    "原有结束/回转算术另存参数参考，实际结束、阻回和多充能链尚未绑定；经过伤害独立列条件来源。",
                ],
            )
        )
    snow = result.get("snow_field_reference")
    if snow:
        sections.append(
            section(
                "snow_field",
                "积雪场地 · 覆盖与首跳待核验",
                [
                    metric("per_tick", "每次积雪跳伤条件参考", snow["per_tick_damage_reference"]),
                    metric("interval", "跳伤间隔参数", snow["tick_interval_parameter_seconds"], "秒"),
                    metric("coverage", "声明积雪覆盖比例", snow["declared_coverage_fraction"] * 100, "%"),
                    metric("ticks", "实际积雪跳伤时刻", None, "秒"),
                ],
                [
                    "目标条件：" + snow["target_condition_reference"] + "。",
                    "本体攻击范围不代表积雪场地范围；覆盖比例不确定首跳或覆盖区间。无限技能没有固定完整总伤，技能后雪的生命周期未知。",
                ],
            )
        )
    next_heal = result.get("next_attack_healing_reference")
    if next_heal:
        sections.append(
            section(
                "next_attack_healing",
                "下次攻击治疗 · 获取与结束待核验",
                [
                    metric("per_heal", "单名友方治疗条件参考", next_heal["per_heal_reference"], "生命"),
                    metric("recipients", "单次治疗目标上限", next_heal["recipient_limit"], "名"),
                    metric("charges", "可充能次数参数", next_heal["charge_count_parameter"], "次"),
                    metric("acquisition", "实际友方治疗时刻", None, "秒"),
                ],
                [
                    "友方条件："
                    + next_heal["recipient_condition_reference"]
                    + "；符合条件的受疗人数采用情景输入。",
                    "敌方供靶区间不代表友方受疗资格；零窗口/零受疗目标不生成治疗。获取、阈值判断、结束和多充能链未核验。",
                ],
            )
        )
    liftoff = result.get("aglna_liftoff_reference")
    if liftoff:
        sections.append(
            section(
                "aglna_liftoff",
                "重力自定义 · 起飞阶段待核验",
                [
                    metric("chant", "吟唱时长参数参考", liftoff["chant_duration_parameter_seconds"], "秒"),
                    metric(
                        "duration_parameter",
                        "原始技能持续参数",
                        liftoff["nominal_skill_duration_parameter_seconds"],
                        "秒",
                    ),
                    metric(
                        "conditional_damage",
                        "已有孤立攻击阶段条件伤害参考",
                        liftoff["cast_attack_phase_reference"]["conditional_damage"],
                    ),
                    metric("takeoff", "实际起飞时刻", None, "秒"),
                ],
                [
                    "观察窗口按给定长度保留，不因扣除后回加chant参数变长。",
                    "保留旧攻击阶段参数参考，不将孤立阶段事件当作实际开启后的命中时刻；起飞、循环和结束绑定未知。",
                ],
            )
        )
    manual_close = result.get("manual_close_reference")
    if manual_close:
        sections.append(
            section(
                "manual_close",
                "地狱变相 · 关闭尾段待核验",
                [
                    metric(
                        "declared_terminal",
                        "指定尾段时长参考",
                        manual_close["declared_terminal_seconds"],
                        "秒",
                    ),
                    metric(
                        "terminal_limit",
                        "原始尾段时长参数",
                        manual_close["terminal_limit_parameter_seconds"],
                        "秒",
                    ),
                    metric(
                        "four_hit", "单次四连伤害条件参考", manual_close["four_hit_attack_damage_reference"]
                    ),
                    metric(
                        "active_reference",
                        "未指定关闭时刻的原有技能来源参考",
                        manual_close["active_body_damage_reference"],
                    ),
                    metric("close_time", "实际主动关闭时刻", None, "秒"),
                ],
                [
                    "尾段时长不等于关闭时刻，不从开启时刻重复排四连，也不扩长给定观察窗口。",
                    "关闭决定前后阶段有效攻击，转换绑定及实际时钟未知；两阶段参数不能当作完整总伤。",
                ],
            )
        )
    ines_dot = result.get("ines_dot_reference")
    if ines_dot:
        sections.append(
            section(
                "ines_dot",
                "淬影突袭 · 持续伤害待核验",
                [
                    metric("per_second", "每秒伤害条件参考", ines_dot["per_second_damage_reference"]),
                    metric("duration", "持续时间参数", ines_dot["duration_parameter_seconds"], "秒"),
                    metric("first_tick", "实际首跳", None, "秒"),
                    metric("ticks", "实际跳数", None, "次"),
                ],
                [
                    "下次攻击命中是持续伤害必要来源；无有效出手参考时不生成持续伤害。",
                    "3秒和每秒伤害参数不证明首跳、刷新或边界，不生成3个假定跳伤；物理攻击参考小计保留。",
                ],
            )
        )
