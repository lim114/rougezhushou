from rouge.core.formatting import metric, section

from .context import readable_description


def add_modules_and_summons(result, sections):
    mei = result.get("mei_s1_reference")
    if mei:
        clock = mei["parameter_clock_reference"]
        sections.append(
            section(
                "mei_s1",
                "麻痹弹 · 下次攻击与结束待核验",
                [
                    metric("per_hit", "单次物理伤害条件参考", mei["per_hit_damage_reference"]),
                    metric("sluggish", "停顿持续参数", mei["sluggish_duration_parameter_seconds"], "秒"),
                    metric("parameter_initial", "常规动作算例初动", clock["initial_seconds"], "秒"),
                    metric("parameter_cycle", "常规动作算例回转", clock["cycle_seconds"], "秒"),
                    metric("actual_end", "实际技能结束", None, "秒"),
                ],
                [
                    "观察窗口保持声明值；下次攻击可等待后续有效供靶，只保留一次出手参考。",
                    "常规动作与手动时序的充能结果仅作参数算例；实际S1动作绑定、结束/阻回与完整周期未知。",
                ],
            )
        )
    mizuki = result.get("mizuki_s1_reference")
    if mizuki:
        sections.append(
            section(
                "mizuki_s1",
                "唤醒 · 下次攻击与结束待核验",
                [
                    metric("physical", "单次物理伤害条件参考", mizuki["physical_per_hit_reference"]),
                    metric("arts", "单次额外法术条件参考", mizuki["arts_per_hit_reference"]),
                    metric("actual_end", "实际技能结束", None, "秒"),
                ],
                [
                    "有效出手获取仅用已有常规参考；零窗口、无目标或全程打断不生成技能来源。",
                    "下次攻击不当作开启瞬间命中；当前动作绑定、结束/阻回与完整周期未核验。",
                ],
            )
        )
    mizuki_amb_y = result.get("mizuki_amb_y_reference")
    if mizuki_amb_y:
        sections.append(
            section(
                "mizuki_amb_y",
                "水月AMB-Y · 天赋与回复待核验",
                [
                    metric(
                        "first_talent",
                        "原版第一天赋单次法术条件参考",
                        mizuki_amb_y["original_first_talent"]["per_hit_damage_reference"],
                    ),
                    metric("extra_recovery", "模组实际额外回复", mizuki_amb_y["actual_extra_healing"]),
                ],
                [
                    "原版第一天赋参数保留条件参考；隐藏能力是否附着及与原天赋并存未核验，完整伤害未知。",
                    "每击杀回复描述只保留来源；实际额外回复与触发时钟未知，未排治疗事件。",
                ],
            )
        )
    gnosis_module = result.get("gnosis_isw_a_reference")
    if gnosis_module:
        sections.append(
            section(
                "gnosis_isw_a",
                "灵知ISW-A · 天赋与持续法术待核验",
                [
                    metric(
                        "dot_per_tick", "每跳法术伤害条件参考", gnosis_module["per_tick_damage_reference"]
                    ),
                    metric(
                        "dot_scale",
                        "每跳攻击倍率参数",
                        gnosis_module["dot_parameters"]["atk_scale"] * 100,
                        "%",
                    ),
                    metric(
                        "dot_interval", "持续法术间隔参数", gnosis_module["dot_parameters"]["interval"], "秒"
                    ),
                    metric("dot_count", "实际持续法术跳数", gnosis_module["actual_tick_count"], "次"),
                ],
                [
                    readable_description(gnosis_module["trait_description"], gnosis_module["dot_parameters"]),
                    "原版坚冰保留条件参考；模组能力与原天赋的实际并存、隐藏附着及增长/重置顺序未核验。",
                    "自身在场及寒冷/冻结只列原描述条件；首跳、攻击快照、状态覆盖和技能后生命周期未知，未排持续法术事件。",
                    "初始未寒冷不证明后续不会寒冷；普通攻击附加1秒寒冷参数不证明持续法术时钟。",
                ],
            )
        )
    gnosis = result.get("gnosis_s1_reference")
    if gnosis:
        sections.append(
            section(
                "gnosis_s1",
                "高速思考 · 两段时间待核验",
                [
                    metric("per_hit", "每段伤害条件参考", gnosis["per_hit_damage_reference"]),
                    metric("two_hits", "两段合计条件参考", gnosis["two_hit_damage_reference"]),
                    metric("gap", "实际两段间隔", None, "秒"),
                ],
                [
                    "没有有效出手参考时不生成两段伤害；两段的实际技能绑定、间隔和结束相位未核验。",
                    "不把原版两事件默认当同刻命中，不从普通攻击结束推导完整周期。",
                ],
            )
        )
    drone_lifecycle = result.get("drone_lifecycle_reference")
    if drone_lifecycle:
        sections.append(
            section(
                "drone_aura",
                "狼群光环 · 覆盖与跳伤待核验",
                [
                    metric("per_tick", "单次跳伤条件参考", drone_lifecycle["aura_per_tick_damage_reference"]),
                    metric(
                        "interval",
                        "每秒伤害描述间隔",
                        drone_lifecycle["aura_interval_description_seconds"],
                        "秒",
                    ),
                    metric("first_tick", "实际首跳", None, "秒"),
                    metric("tick_count", "实际跳伤次数", None, "次"),
                ],
                [
                    "光环围绕全场追敌的浮游单元且不叠加；本体攻击范围没有目标不证明光环无覆盖。",
                    "单元位置、首跳与边界未知时不按技能时长生成满覆盖跳伤；零窗口或目标立即消失不产生来源。",
                ],
            )
        )
        if "unbound_attack_times_parameter" in drone_lifecycle:
            sections.append(
                section(
                    "drone_arrival",
                    "特殊浮游单元 · 独立攻击待核验",
                    [
                        metric(
                            "initial",
                            "初始倍率单次伤害条件参考",
                            drone_lifecycle["drone_initial_per_hit_reference"],
                        ),
                        metric(
                            "unbound_parameter",
                            "attack@times原始参数（含义未绑定）",
                            drone_lifecycle["unbound_attack_times_parameter"],
                        ),
                        metric("arrival", "实际到达时间", None, "秒"),
                        metric("hits", "同目标实际命中计数", None, "次"),
                    ],
                    [
                        "S3单元全场追敌，不能用本体范围或被抑制的本体事件生成独立命中与暖机。",
                        "到达、重选目标、暖机及技能结束返回后的连续性未核验；本体攻击参考小计保留。",
                    ],
                )
            )
    summon_routes = result.get("wisdel_summon_qualification_reference")
    if summon_routes:
        talent = summon_routes["talent_route"]
        route = summon_routes["skill_route"]
        status = lambda path: "已达原表培养门槛" if path["cultivation_qualified"] else "未达原表培养门槛"
        level_source = route["selected_level_source"]
        skill_text = (
            readable_description(level_source["description"], level_source["values"])
            if level_source
            else "…".join(route["original_common_fragments"])
        )
        sections.append(
            section(
                "wisdel_summon_qualification",
                "魂灵之影 · 本体召唤途径培养资料",
                [
                    metric("talent_qualification", talent["name"] + " · 精二1级门槛", status(talent)),
                    metric("s3_qualification", "第三技能 · 精二1级门槛", status(route)),
                    metric(
                        "s3_selected", "当前是否选中第三技能", "是" if route["currently_selected"] else "否"
                    ),
                ],
                [
                    "第二天赋原文：" + readable_description(talent["description"], {}),
                    ("当前第三技能原文：" if level_source else "第三技能各级原文共通部分（省略数量）：")
                    + skill_text,
                    "以上仅列固定原表第二天赋与第三技能两条本体途径的培养资格，不表示实际召唤、当前存在或已完成施放。",
                    "魂灵数量与施放次数仍是窗口来源声明，未确定其来源归属；本资料不涵盖模组或藏品可能附着的全部途径。",
                    "实际来源、存活和施放时钟仍待核验；未改变指定次数的条件参考。",
                ],
            )
        )
    wisdel = result.get("wisdel_secondary_reference")
    if wisdel:
        sections.append(
            section(
                "wisdel_secondary",
                "好礼与余震 · 次生事件待核验",
                [
                    metric(
                        "probability",
                        "单次判定概率描述参数",
                        wisdel["described_single_check_probability"] * 100,
                        "%",
                    ),
                    metric("explosion", "单次残影爆炸条件参考", wisdel["explosion_per_hit_reference"]),
                    metric("expected_count", "实际爆炸期望次数", None, "次"),
                    metric("secondary_clock", "余震命中时间", None, "秒"),
                ]
                + (
                    [
                        metric(
                            "ghost_count", "指定魂灵之影施放次数参考", wisdel["ghost_casts_requested"], "次"
                        ),
                        metric(
                            "ghost_per_cast",
                            "魂灵之影单次条件伤害",
                            wisdel["ghost_per_cast_damage_reference"],
                        ),
                        metric(
                            "ghost_declared_damage",
                            "指定次数条件伤害参考",
                            wisdel["ghost_declared_count_damage_reference"],
                        ),
                        metric("ghost_times", "魂灵之影施放时刻", None, "秒"),
                    ]
                    if wisdel.get("ghost_casts_requested")
                    else []
                ),
                [
                    "没有有效出手参考时不生成技能来源；出手参考不证明余震或残影实际命中。",
                    "随机独立性、残影刷新/消耗顺序未核验，不套用多次独立判定公式；S1完整结束与周期未知。",
                    "指定魂灵施放次数只列窗口条件参考，不证明完整施放或周期归属，不在两个阶段重复计入。",
                ],
            )
        )
    module_reference = result.get("mechanist_module_reference")
    if module_reference:
        rows = []
        for index, packet in enumerate(module_reference["packets"]):
            key = "packet_" + str(index) + "_"
            rows.extend(
                [
                    metric(
                        key + "attack", packet["name"] + " · 稳定攻击参考", packet["source_attack_reference"]
                    ),
                    metric(
                        key + "skill_scale",
                        packet["name"] + " · 原包倍率",
                        packet["skill_attack_scale"],
                        "倍",
                    ),
                    metric(
                        key + "module_scale",
                        packet["name"] + " · 模组包倍率",
                        packet["module_attack_scale"],
                        "倍",
                    ),
                    metric(key + "raw", packet["name"] + " · 减伤前条件量", packet["selected_raw_packet"]),
                    metric(key + "damage", packet["name"] + " · 单包条件伤害", packet["per_hit_reference"]),
                ]
            )
            if packet["modeled_or_declared_count"] is not None:
                rows.append(
                    metric(
                        key + "count",
                        packet["name"] + " · 既有预览/声明次数",
                        packet["modeled_or_declared_count"],
                        "次",
                    )
                )
                rows.append(
                    metric(
                        key + "subtotal",
                        packet["name"] + " · 固定条件次数小计",
                        packet["conditional_count_damage_reference"],
                    )
                )
            if packet["blocker_unknown_candidates"]:
                rows.extend(
                    [
                        metric(
                            key + "unblocked",
                            packet["name"] + " · 未满足阻挡条件的候选",
                            packet["blocker_unknown_candidates"][0],
                        ),
                        metric(
                            key + "blocked",
                            packet["name"] + " · 满足阻挡条件的候选",
                            packet["blocker_unknown_candidates"][1],
                        ),
                    ]
                )
        rows.extend(
            [
                metric(
                    "static_subtotal",
                    "静态条件次数小计",
                    module_reference["conditional_count_damage_reference"],
                ),
                metric(
                    "static_window",
                    "既有预览窗口条件小计",
                    module_reference["modeled_window_damage_reference"],
                ),
                metric("actual_total", "完整实际技能伤害", None),
                metric("collision", "实际冲锋碰撞时刻", None, "秒"),
            ]
        )
        sections.append(
            section(
                "mechanist_module_reference",
                "机械师模组 · 明确选择的静态单包条件",
                rows,
                module_reference["notes"],
            )
        )


def add_neural_references(result, sections):
    charge = result.get("charge_reference")
    if charge:
        sections.append(
            section(
                "charge_reference",
                "结构性原理 · 冲锋次数参考",
                [
                    metric("hits", "指定情景命中次数", charge["hits_requested"], "次"),
                    metric("per_hit", "每次冲锋伤害参考", charge["per_hit_damage"]),
                    metric("declared_damage", "给定次数伤害参考", charge["declared_count_damage"]),
                    metric("collision", "冲锋碰撞时刻", None, "秒"),
                ],
                [
                    "次数参考不证明碰撞时间或完整施放次数；技能阶段和周期总伤未知。",
                    "本体0.8秒落地延迟不用于冲锋。",
                ],
            )
        )
    incoming = result.get("neural_incoming_reference")
    if incoming:
        sections.append(
            section(
                "neural_incoming",
                "堕梦 · 目标攻击时间待确认",
                [
                    metric("attacks", "指定目标普通攻击次数", incoming["attacks_requested"], "次"),
                    metric("buildup", "每次普通攻击损伤参数", incoming["buildup_per_attack"], "损伤值"),
                    metric("first_attack", "目标首个普通攻击时刻", None, "秒"),
                ],
                [
                    "次数不确定攻击时刻，不按技能时长或观察窗口均匀分配。",
                    "缺少事件时刻时，损伤积累、爆发序列和受影响的完整总伤未知；保留已排程法伤小计。",
                ],
            )
        )
    binding = result.get("neural_s1_reference")
    if binding:
        sections.append(
            section(
                "neural_s1",
                "暗夜回声 · 束缚倍率待核验",
                [
                    metric("direct_ratio", "附带损伤攻击力比例", binding["direct_buildup_ratio"] * 100, "%"),
                    metric(
                        "direct_raw",
                        "单段未计束缚倍率的损伤基础参考",
                        binding["direct_buildup_raw"],
                        "损伤值",
                    ),
                    metric(
                        "binding_multiplier", "束缚期间神经损伤倍率参数", binding["binding_multiplier"], "倍"
                    ),
                    metric("binding_duration", "束缚持续时间参数", binding["binding_duration_seconds"], "秒"),
                ],
                [
                    "倍率只作用于该次束缚期间；首次生效、黑板初始化与刷新顺序尚未核验。",
                    "参数和未计倍率的基础参考不等于当前目标实际积累；受影响的爆发次数与完整总伤未知。",
                    "已计法伤小计沿用原版两段动作参考，不包含未知的神经爆发。",
                ],
            )
        )
    neural_skill = result.get("neural_skill_reference")
    if neural_skill:
        sections.append(
            section(
                "neural_skill",
                "空剧场 · 持续损伤待核验",
                [
                    metric(
                        "buildup_ratio",
                        "持续神经损伤攻击力比例",
                        neural_skill["periodic_buildup_ratio"] * 100,
                        "%",
                    ),
                    metric(
                        "buildup_raw",
                        "单次持续神经损伤原始参考",
                        neural_skill["periodic_buildup_raw"],
                        "损伤值",
                    ),
                    metric("interval", "持续神经损伤间隔", neural_skill["periodic_interval"], "秒"),
                    metric("first_tick", "持续神经损伤首跳时刻", None, "秒"),
                ],
                [
                    "技能期间先造成神经损伤才有后续持续损伤；未命中不生成持续损伤。",
                    "首跳、刷新与爆发后生命周期尚未查明；不根据攻击间隔猜首跳，不假设离开范围就终止。",
                    "持续损伤会改变神经爆发序列，因此受影响的爆发次数与完整总伤未知，小计仅保留可确定法伤。",
                ],
            )
        )
    neural_reference = result.get("neural_relic_reference")
    bait_reference = result.get("neural_bait_reference")
    if bait_reference:
        sections.append(
            section(
                "neural_bait",
                "本能的召唤 · 诱饵持续效果待核验",
                [
                    metric("trigger_count", "指定诱饵触发次数", bait_reference["triggers_requested"], "次"),
                    metric("snapshot_attack", "诱饵部署时攻击力快照", None),
                    metric("duration", "单次效果持续时间", bait_reference["duration_seconds"], "秒"),
                    metric("interval", "持续效果间隔", bait_reference["tick_interval_seconds"], "秒"),
                    metric(
                        "arts_ratio", "单次法伤攻击力比例", bait_reference["arts_attack_scale"] * 100, "%"
                    ),
                    metric(
                        "buildup_ratio",
                        "单次神经损伤攻击力比例",
                        bait_reference["buildup_attack_ratio"] * 100,
                        "%",
                    ),
                    metric("first_tick", "持续效果首跳时刻", None, "秒"),
                ],
                [
                    "效果使用诱饵部署时的攻击快照；退场触发，次数不能确定退场时刻。",
                    "诱饵神经损伤不受损伤抵抗；持续效果首跳、刷新及叠加未核验。",
                    "尚未排程诱饵效果，不使用固定25秒触发间隔；受影响的完整总伤与爆发次数未知。",
                ],
            )
        )
    if neural_reference:
        sections.append(
            section(
                "river_neural",
                "河谷祭祈 · 神经爆发参考",
                [
                    metric("instant_raw", "单次瞬时爆发原始伤害", neural_reference["instant_raw_damage"]),
                    metric(
                        "instant_adjusted",
                        "单次瞬时爆发减伤后参考",
                        neural_reference["instant_adjusted_damage"],
                    ),
                    metric(
                        "periodic_raw",
                        "冷却期额外持续伤害单次原始量",
                        neural_reference["periodic_raw_damage"],
                    ),
                    metric(
                        "periodic_interval", "额外持续伤害间隔", neural_reference["periodic_interval"], "秒"
                    ),
                    metric("first_tick", "额外持续伤害首跳时刻", None, "秒"),
                ],
                [
                    "仅放大神经爆发的瞬时分项，不放大干员附带元素伤害或损伤积累。",
                    "已确认产生效果后首跳等待1秒，效果在神经爆发结束时终止；实际首跳时刻和每跳麻痹条件尚未确认，未生成实际追加跳数或完整总量。",
                    "四元素倍率、生命周期和条件逐跳规则见河谷机制资料；资料原始量不等于当前情景实际生命伤害。",
                ],
            )
        )
    return neural_reference
