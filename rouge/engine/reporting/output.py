import math

from rouge.core.formatting import metric, section


def has_damage(op, number):
    if op == "kaltsit":
        return number == 2
    if op == "silverash":
        return number != 1
    if op in ("char_151_myrtle", "char_298_susuro", "char_196_sunbr"):
        return False
    if op == "char_2025_shu":
        return number == 3
    if op == "char_4202_haruka":
        return number in (2, 3)
    return True


def has_healing(op, number):
    return (
        op
        in (
            "kaltsit",
            "char_196_sunbr",
            "char_2025_shu",
            "char_298_susuro",
            "char_1037_amiya3",
            "char_4202_haruka",
        )
        or (op == "char_151_myrtle" and number == 2)
        or (op == "char_1044_hsgma2" and number == 2)
    )


def fee_section(scenario, bb, skill):
    op = scenario["operator"]
    number = scenario["skill"]
    immediate = gradual = 0
    unplaced_shadow = False
    if op == "char_151_myrtle":
        gradual = bb["value"]
    elif op == "char_4228_closur":
        if number == 1:
            casts = scenario.get("closure_prior_casts", 0)
            if (
                isinstance(casts, bool)
                or not isinstance(casts, (int, float))
                or not math.isfinite(casts)
                or int(casts) != casts
                or not 0 <= casts <= 1000
            ):
                raise ValueError("已使用技能次数需要为0–1000的有限整数。")
            gradual = min(bb["cost_add_max"], bb["cost"] + casts * bb["cost_per_add"])
        elif number == 2:
            immediate = bb["cost"]
            gradual = bb["cost_period"]
        else:
            gradual = bb["cost_period"]
    elif op == "char_4087_ines":
        counts = skill["hit_counts"]
        if number == 1:
            immediate = bb["cost"] * counts.get("淬影突袭物理攻击", 0)
        elif number == 2:
            gradual = bb["cost"] * counts.get("暗夜无明递增攻速攻击", 0)
        else:
            shadow_count = counts.get("收回影哨", 0)
            unplaced_shadow = shadow_count is None
            immediate = 0 if unplaced_shadow else bb["cost"] * shadow_count
            gradual = bb["cost"] * counts.get("技能攻击", 0)
    elif op == "silverash" and number == 1:
        immediate = bb["cost"]
    elif op == "silverash" and number == 3:
        immediate = bb["svash2_s_3[start_cost].cost"]
        gradual = 24 * bb["svash2_s_3[cost].cost"]
    else:
        if not any(r["kind"] == "skill_start_dp" for r in scenario.get("_relic_rules", [])):
            return None
    immediate += sum(r["value"] for r in scenario.get("_relic_rules", []) if r["kind"] == "skill_start_dp")
    known_total = immediate + gradual
    total = None if unplaced_shadow else known_total
    duration = skill["duration_seconds"]
    cycle = skill["cycle_seconds"]
    rows = [metric("per_cast", "单次技能回费", total, "费")]
    if unplaced_shadow:
        rows += [
            metric("known_subtotal", "已排程本体/开启回费参考小计", known_total, "费"),
            metric("shadow_per_hit", "影哨每个路径伤害事件回费参数", bb["cost"], "费"),
        ]
    if immediate:
        rows.append(
            metric(
                "immediate",
                "下次攻击回费条件参考" if op == "char_4087_ines" and number == 1 else "开启时立即回费",
                immediate,
                "费",
            )
        )
    if gradual:
        rows.append(metric("gradual", "持续回费合计", gradual, "费"))
    if duration:
        rows.append(
            metric("active_rate", "技能内平均回费", total / duration if total is not None else None, "费/秒")
        )
    if cycle:
        rows.append(
            metric("cycle_rate", "本轮周期平均回费", total / cycle if total is not None else None, "费/秒")
        )
    elif skill.get("mode") != "deployment":
        rows.append(metric("cycle_rate", "本轮周期平均回费", None, "费/秒"))
    notes = [
        "主动技能产生的费用，未包含系统自然回费；不等于扣除部署费用后的净收益。",
        "费用总量以完整技能为准，短观察窗口不替代它。",
    ]
    if op == "char_4228_closur" and number == 1:
        notes.append("本次回费按部署后此前的技能次数情景计算（尚未自动读取），达到上限后不再成长。")
        rows.append(metric("mature_per_cast", "成长完成后单次回费", bb["cost_add_max"], "费"))
        rows.append(
            metric(
                "mature_cycle_rate",
                "成长完成后周期平均",
                bb["cost_add_max"] / cycle if cycle else None,
                "费/秒",
            )
        )
    if op == "char_4087_ines":
        notes.append(
            "按当前单目标持续供靶的有效攻击/伤害事件估算；持续法术跳数不当作额外回费。其他敌人的影哨路径命中未默认加入。"
        )
        if unplaced_shadow:
            notes.append("影哨路径碰撞尚未定位；每个伤害事件回费只列参数，未确认开启时回费或完整技能回费。")
        if number == 3 and scenario.get("ines_first_deployment"):
            notes.append("首次部署只放影哨后离场，此次没有伤害回费；免部署费是费用免除，不是产生费用。")
    return section("dp", "费用收益", rows, notes)


def current_output_breakdown_sections(result):
    """Show existing observation fields without rebuilding totals or clocks."""
    components = result.get("components")
    legacy = "components" not in result
    if legacy:
        components = []
        if "hits" in result and "per_hit" in result and "total_damage" in result:
            components.append(
                {
                    "name": "既有技能伤害字段",
                    "damage_type": result.get("damage_type", "damage_reference"),
                    "hits": result["hits"],
                    "per_hit": result["per_hit"],
                    "total": result["total_damage"],
                }
            )
        if "hits" in result and "per_heal" in result and "total_healing" in result:
            components.append(
                {
                    "name": "既有技能治疗字段",
                    "damage_type": "healing",
                    "hits": result["hits"],
                    "per_hit": result["per_heal"],
                    "total": result["total_healing"],
                }
            )
    if not components:
        return []
    categories = {
        "damage": ("伤害", "伤害"),
        "healing": ("潜在治疗", "治疗"),
        "regeneration": ("独立生命回复", "生命"),
        "buildup": ("潜在损伤积累", "损伤积累"),
        "other": ("其他输出字段", ""),
    }
    labels = {
        "physical": "物理伤害",
        "magic": "法术伤害",
        "true": "真实伤害",
        "elemental": "元素伤害",
        "weakness": "择优伤害（物理/法术）",
        "damage_reference": "伤害（原结果未单列类型）",
        "healing": "潜在治疗",
        "regeneration": "独立生命回复",
        "buildup": "潜在损伤积累",
    }
    grouped = {key: [] for key in categories}
    group_notes = {key: [] for key in categories}
    for index, component in enumerate(components):
        dtype = component.get("damage_type")
        group = (
            dtype
            if dtype in ("healing", "regeneration", "buildup")
            else "damage"
            if dtype in ("physical", "magic", "true", "elemental", "weakness", "damage_reference")
            else "other"
        )
        rows = grouped[group]
        notes = group_notes[group]
        unit = categories[group][1]
        name = component.get("name") or "未命名分项"
        prefix = "component_" + str(index) + "_"
        rows.append(
            metric(prefix + "type", name + " · 类型", labels.get(dtype, dtype if dtype is not None else None))
        )
        count_label = "期望次数/份额" if "期望" in name else "模型次数/份额"
        rows.append(metric(prefix + "count", name + " · " + count_label, component.get("hits")))
        amounts = component.get("event_amounts")
        complete_amounts = (
            isinstance(amounts, list)
            and bool(amounts)
            and all(
                isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
                for value in amounts
            )
        )
        variable_amounts = complete_amounts and min(amounts) != max(amounts)
        per_label = "单次量字段（事件量可变）" if variable_amounts else "单次量字段"
        rows.append(metric(prefix + "per_hit", name + " · " + per_label, component.get("per_hit"), unit))
        if variable_amounts:
            rows.extend(
                [
                    metric(
                        prefix + "event_mean", name + " · 已给逐事件量均值", sum(amounts) / len(amounts), unit
                    ),
                    metric(prefix + "event_min", name + " · 已给逐事件量下限", min(amounts), unit),
                    metric(prefix + "event_max", name + " · 已给逐事件量上限", max(amounts), unit),
                ]
            )
            notes.append(name + "：均值和范围仅取自已有逐事件量；单次量字段照原值保留，不代表每次相同。")
        elif isinstance(amounts, list) and any(
            value is None
            or not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            for value in amounts
        ):
            notes.append(name + "：逐事件量含未知或不可用值，未生成均值和范围。")
        pending = "actual_total" in component and component["actual_total"] is None
        rows.append(
            metric(
                prefix + "total",
                name + " · " + ("条件总量参考" if pending else "分项模型总量"),
                component.get("total"),
                unit,
            )
        )
        if "actual_total" in component:
            rows.append(
                metric(prefix + "actual_total", name + " · 实际总量字段", component["actual_total"], unit)
            )
            if pending:
                notes.append(name + "：实际总量未知，条件总量不能补成已确认输出。")
    blocks = []
    for key, (title, unit) in categories.items():
        rows = grouped[key]
        if not rows:
            continue
        notes = [
            "这里列当前情景返回的分项；有观察窗口时是该窗口字段，不是完整施放或本轮周期。",
            "模型次数可表示命中、持续量或期望份额，不证明实际攻击次数；总量照原字段，不用单次量乘次数重算。",
            "召唤、回复及元素专项表可能已汇总这些来源；本表只展开，不再相加。",
        ]
        if legacy:
            notes.append("原结果未提供分项列表；这里只列已有技能字段，不生成事件、额外目标次数或类型。")
        if key == "damage" and result.get("total_damage") is None:
            notes.append("整体伤害仍未知；以下已有分项字段和条件参考不构成完整伤害总量。")
        if key == "healing":
            notes.append("潜在治疗不等于有效受疗；不反推受疗人数，也不包含独立生命回复。")
            if result.get("total_healing") is None:
                notes.append("整体治疗仍未知；以下已有分项字段和条件参考不构成完整治疗总量。")
        if key == "regeneration":
            notes.append("独立生命回复不并入伤害或直接治疗；是否实际生效继续按原情景和来源限制。")
        if key == "buildup":
            notes.append("损伤积累不是敌人生命伤害，也不自动等于爆发次数或爆发伤害。")
        blocks.append(
            section("output_breakdown_" + key, "当前情景输出分项 · " + title, rows, notes + group_notes[key])
        )
    return blocks


def add_attack_output(estimate, skill, sections, mode, op, number, result, scenario, nonrepeat):
    changed = []
    base_speed = estimate["base_stats"].get("attack_speed_reference", estimate["base_stats"]["attack_speed"])
    skill_speed = skill.get("skill_attack_speed_reference", skill["skill_attack_speed"])
    for key, label, value, base, unit in (
        ("skill_attack", "技能期间攻击力", skill["skill_attack"], estimate["base_stats"]["attack"], ""),
        ("skill_speed", "技能期间攻速", skill_speed, base_speed, "游戏数值单位"),
    ):
        if value != base:
            changed.append(metric(key, label, value, unit))
    if skill_speed != skill["skill_attack_speed"]:
        changed.append(
            metric("skill_speed_timing", "技能攻击间隔使用攻速", skill["skill_attack_speed"], "游戏数值单位")
        )
    if changed:
        sections.append(section("skill_stats", "技能属性变化", changed))
    windowed = mode in ("infinite", "switch", "passive")
    if has_damage(op, number):
        rows = []
        if not windowed:
            rows.append(metric("per_cast", "单次技能总伤", skill["total_damage"]))
            if skill["duration_seconds"] and skill["total_damage"] is not None:
                rows.append(
                    metric(
                        "active_dps",
                        "技能阶段平均 DPS",
                        skill.get("phase_damage", skill["total_damage"]) / skill["duration_seconds"],
                        "伤害/秒",
                    )
                )
        window_damage = skill.get("window_damage", result["total_damage"])
        if windowed or "window_seconds" in scenario or skill["total_damage"] != window_damage:
            rows.append(
                metric(
                    "window_damage",
                    "情景伤害参考（含给定冲锋次数）" if result.get("charge_reference") else "观察窗口总伤",
                    window_damage,
                )
            )
            if skill.get("window_seconds") is not None:
                rows.append(metric("window_seconds", "伤害观察窗口", skill["window_seconds"], "秒"))
            if skill.get("window_seconds"):
                rows.append(
                    metric(
                        "window_dps",
                        "情景平均伤害参考" if result.get("charge_reference") else "窗口平均 DPS",
                        window_damage / skill["window_seconds"] if window_damage is not None else None,
                        "伤害/秒",
                    )
                )
        if not nonrepeat:
            rows.append(metric("cycle_dps", "本轮周期 DPS", skill["cycle_dps"], "伤害/秒"))
        sections.append(section("damage", "伤害输出", rows))
    return windowed


def add_totals(result, neural_reference, sections, op, number, skill, windowed, scenario, nonrepeat):
    neural_skill = result.get("neural_skill_reference")
    bait_reference = result.get("neural_bait_reference")
    amiya_continuous = result.get("amiya_continuous_reference")
    wisdel = result.get("wisdel_secondary_reference")
    mizuki = result.get("mizuki_s1_reference")
    mizuki_amb_y = result.get("mizuki_amb_y_reference")
    ines_dot = result.get("ines_dot_reference")
    manual_close = result.get("manual_close_reference")
    liftoff = result.get("aglna_liftoff_reference")
    snow = result.get("snow_field_reference")
    unbound = result.get("unbound_cast_reference")
    external = result.get("external_event_reference")
    chen_phase = result.get("chen_phase_reference")
    binding = result.get("neural_s1_reference")
    incoming = result.get("neural_incoming_reference")
    subtotals = result.get("known_damage_subtotals")
    if subtotals:
        generic_note = "这些数值只包含已保留的本体来源参考，不含未核验的次生事件，不能当作完整输出。"
        river_note = "这些数值不包含河谷祭祈未排程的额外持续伤害，不能当作完整总伤或完整 DPS。"
        subtotal_notes = [
            "这些数值仅包含可确定法伤，不含持续损伤及受其影响的未知爆发，不能当作完整总伤或完整 DPS。"
            if neural_skill
            else "这些数值仅包含已排程的本体法伤，不含诱饵持续效果和受其影响的未知爆发，不能当作完整输出。"
            if bait_reference
            else generic_note
            if amiya_continuous
            or wisdel
            or mizuki
            or mizuki_amb_y
            or ines_dot
            or manual_close
            or liftoff
            or snow
            or unbound
            or external
            or chen_phase
            or result.get("drone_lifecycle_reference")
            or binding
            or incoming
            else river_note
            if neural_reference
            else generic_note
        ]
        if binding:
            subtotal_notes.append(
                "暗夜回声的束缚倍率首次生效与刷新顺序尚未核验；小计不含受其影响的未知神经爆发。"
            )
        if incoming:
            subtotal_notes.append("堕梦的目标普通攻击次数没有事件时刻；小计不含受其影响的未知神经爆发。")
        if neural_reference and subtotal_notes[0] != river_note:
            subtotal_notes.append(river_note)
        sections.append(
            section(
                "known_damage_subtotals",
                "已建模伤害小计",
                [
                    metric("cast", "单次技能已计伤害小计", subtotals["total_damage"]),
                    metric("window", "观察窗口已计伤害小计", subtotals["window_damage"]),
                    metric("cycle", "本轮周期已计伤害小计", subtotals["cycle_damage"]),
                    metric("cycle_dps", "已计部分本轮周期 DPS", subtotals["cycle_dps"], "伤害/秒"),
                ],
                subtotal_notes,
            )
        )
    healing_subtotals = result.get("known_healing_subtotals")
    if healing_subtotals:
        sections.append(
            section(
                "known_healing_subtotals",
                "已建模治疗小计",
                [
                    metric("cast", "单次技能已计治疗小计", healing_subtotals["total_healing"]),
                    metric("window", "观察窗口已计治疗小计", healing_subtotals["window_healing"]),
                    metric("cycle", "本轮周期已计治疗小计", healing_subtotals["cycle_healing"]),
                ],
                ["只含已保留的本体治疗参考，不含未定位的独立治疗来源，不能当作完整治疗。"],
            )
        )
    if has_healing(op, number):
        rows = []
        window_healing = skill["window_healing"]
        if not windowed:
            rows.append(metric("per_cast", "单次技能总治疗", skill["total_healing"]))
            if skill["duration_seconds"] and skill["total_healing"] is not None:
                rows.append(
                    metric(
                        "active_hps",
                        "技能阶段平均 HPS",
                        skill.get("phase_healing", skill["total_healing"]) / skill["duration_seconds"],
                        "治疗/秒",
                    )
                )
        if windowed or "window_seconds" in scenario or window_healing != skill["total_healing"]:
            rows.append(metric("window_healing", "观察窗口治疗", window_healing))
            if skill.get("window_seconds") is not None:
                rows.append(metric("window_seconds", "治疗观察窗口", skill["window_seconds"], "秒"))
            if skill.get("window_seconds"):
                rows.append(
                    metric(
                        "window_hps",
                        "窗口平均 HPS",
                        window_healing / skill["window_seconds"] if window_healing is not None else None,
                        "治疗/秒",
                    )
                )
        if not nonrepeat:
            rows.append(metric("hps", "本轮周期 HPS", skill["cycle_hps"], "治疗/秒"))
        sections.append(
            section("healing", "治疗输出", rows, ["满额潜在治疗，未扣过量治疗；生命回复和屏障单独列出。"])
        )
