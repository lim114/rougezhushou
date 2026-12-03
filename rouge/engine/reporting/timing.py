from rouge.core.formatting import metric, section


def add_timing(result, skill, sections, shu_sp, op):
    timing = result.get("timing", {})
    multi = next(
        (s.get("multi_melee_reference") for s in timing.get("streams", []) if s.get("multi_melee_reference")),
        None,
    )
    if multi:
        if skill["initial_seconds"] is None:
            sections[0]["metrics"][0]["reason"] = "初始技力不足；普攻充能与首次施放的观察相位尚未确认"
        for row in sections[0]["metrics"][1:]:
            row["reason"] = "实际结束、阻回与普攻恢复的观察相位尚未确认"
        sections.append(
            section(
                "multi_melee",
                "暗夜回声 · 两段动作参考",
                [
                    metric("raw_interval", "动画缩放使用的原始攻击周期", multi["raw_interval_seconds"], "秒"),
                    metric("animation_scale", "动画时间比例", multi["animation_scale"]),
                    metric("relative_wait", "两段相对等待", multi["relative_wait_frames"], "帧"),
                    metric(
                        "relative_wait_seconds",
                        "两段相对等待时间",
                        multi["relative_wait_frames"] / 30
                        if multi["relative_wait_frames"] is not None
                        else None,
                        "秒",
                    ),
                ],
                [
                    (
                        "原版技能与动作的对应关系来自安装资源；这里只使用原版动作锚点作局外参考，不代表当前皮肤或客户端精确首伤帧。"
                        if multi["selected_motion"] == "Skill_1"
                        else "当前手动选择的是普通攻击动作预览；安装资源中的一技能实际动作是Skill_1，未将此预览动作声明为技能真实绑定。"
                    ),
                    "段间等待按未取整攻击周期缩放，再以30Hz取最近偶数帧且至少等待1帧；没有固定0.01秒间隔。",
                    "同次施放锁定同一目标；离开供靶范围不自动换人，目标消失后不继续计算对该目标的伤害。",
                    "完整结束、解除阻回与普攻恢复的实际相位尚未核验，回转和周期伤害保持未知。",
                ],
            )
        )
    if timing.get("mode") == "frames":
        rows = [metric("fps", "模拟逻辑频率", timing["fps"], "帧/秒")]
        primary = next((s for s in timing.get("streams", []) if s["unit"] == op), None)
        if primary:
            rows.extend(
                [
                    metric("interval", "当前攻击间隔", primary["interval_seconds"], "秒"),
                    metric("interval_frames", "当前攻击间隔帧数", primary["interval_frames"], "帧"),
                    metric("windup", "参考前摇", primary["windup_frames"], "帧"),
                    metric("recovery", "参考后摇", primary["recovery_frames"], "帧"),
                    metric(
                        "first_release",
                        (
                            "延迟首击情景出手"
                            if primary.get("three_part_reference") and not primary["known_animation"]
                            else "原版锚点首个出手"
                            if multi
                            else "窗口首个出手"
                        ),
                        primary["release_frames"][0] / 30 if primary["release_frames"] else None,
                        "秒",
                    ),
                    metric(
                        "first_impact",
                        "原版锚点首个命中" if multi else "窗口首个命中/治疗",
                        primary["impact_frames"][0] / 30 if primary["impact_frames"] else None,
                        "秒",
                    ),
                ]
            )
            if "fixed_impact_delay_seconds" in primary:
                rows.append(
                    metric(
                        "fixed_impact_delay", "本体固定落地延迟", primary["fixed_impact_delay_seconds"], "秒"
                    )
                )
        reference_notes = []
        for stream in [*timing.get("streams", []), *timing.get("recharge_streams", [])]:
            original = stream.get("original_animation_reference")
            if original:
                if stream.get("three_part_reference"):
                    note = (
                        "明确选用三段主体候选："
                        + original["reference_label"]
                        + "；主体事件帧不等于首次出手；开始段门、缩放及调度恢复共同影响整条动作，实际回调/开始/结束未知。"
                    )
                elif original.get("static_selection_verified"):
                    note = (
                        "明确选用静态绑定动作参考："
                        + original["reference_label"]
                        + "；默认外观及所列模式的动作选择已核验，帧数仅为动画内条件参考；当前外观、热更新、实际首击回调和结束相位未核验。"
                    )
                elif stream.get("multi_melee_reference"):
                    note = (
                        (
                            "使用已核验的原版技能动作参考："
                            if stream["multi_melee_reference"]["automatic_original_reference"]
                            else "明确选用原版动画参考："
                        )
                        + original["reference_label"]
                        + "；仅局外参考，当前皮肤、热更新与实际出手相位未核验。"
                    )
                else:
                    note = (
                        "明确选用原版动画参考："
                        + original["reference_label"]
                        + "；仅局外参考，实际技能、皮肤与动作选择未绑定。"
                    )
                if original["overridden_by_preview"]:
                    note += " 当前前/后摇被时序测试值覆盖。"
                if note not in reference_notes:
                    reference_notes.append(note)
        sections.append(
            section(
                "execution",
                "战斗时序参考",
                rows,
                [
                    "前后摇与攻击冷却有重叠，不把它们全部再加到攻击间隔上。",
                    "时序资料及模板绑定未完整校准；无前摇资料时保持延迟首击参考。",
                    (
                        "技能相对窗口保留帧参考；独立技力算例不包含四岁周期来源，完整初动、结束后充能与回转未知。"
                        if shu_sp
                        else "初动/回转已按模拟帧处理；额外阻回与结束硬直使用明确提供的时序情景。"
                    ),
                    *reference_notes,
                ],
            )
        )
    seen_parts = set()
    for stream in [*timing.get("streams", []), *timing.get("recharge_streams", [])]:
        parts = stream.get("three_part_reference")
        if parts is None:
            continue
        original = stream["original_animation_reference"]
        identity = (original["reference_id"], parts["cooldown_reference_seconds"])
        if identity in seen_parts:
            continue
        seen_parts.add(identity)
        prefix = "three_part_" + str(len(seen_parts))
        rows = [metric(prefix + "_cooldown", "输入攻击周期参考", parts["cooldown_reference_seconds"], "秒")]
        for index, profile in enumerate(parts["conditional_profiles"]):
            condition = "开始段门成立" if profile["first_attack_condition"] else "开始段门不成立"
            rowkey = prefix + "_" + str(index)
            rows.append(
                metric(
                    rowkey + "_raw_total", condition + "：源段时长合计", profile["source_chain_seconds"], "秒"
                )
            )
            rows.append(
                metric(rowkey + "_speed", condition + "：播放速度参考", profile["playback_speed"], "倍")
            )
            for part, label in (("begin", "开始段"), ("oneshot", "主体段"), ("end", "结束段")):
                rows.append(
                    metric(
                        rowkey + "_" + part,
                        condition + "：缩放后" + label,
                        profile["scaled_segment_seconds"][part],
                        "秒",
                    )
                )
            rows.append(
                metric(
                    rowkey + "_chain",
                    condition + "：缩放后动画合计",
                    profile["animation_only_chain_seconds"],
                    "秒",
                )
            )
            rows.append(
                metric(
                    rowkey + "_event",
                    condition + "：仅动画事件偏移",
                    profile["animation_only_on_attack_offset_seconds"],
                    "秒",
                )
            )
        rows.extend(
            [
                metric(prefix + "_actual_callback", "实际首次出手回调", None, "秒"),
                metric(prefix + "_actual_end", "实际动作结束", None, "秒"),
            ]
        )
        notes = [
            original["reference_label"],
            "两组数值分别以firstAttack门成立/不成立为条件，未选择实际门状态；主体帧不自动填入完整首次出手。",
            "段时长取原件秒数与原生缩放公式；每段等待还受调度恢复相位影响，动画合计/事件偏移不能当作实际回调或结束时钟。",
            "ThreePart配置结束段为空；能力另有结束动作键"
            + parts["ability_end_animation_key"]
            + "，其实际播放/打断/结束时刻仍未知。",
        ]
        if parts["selection"]["method"] == "Random":
            notes.append(
                "普通攻击A/B/C属于随机候选；未设概率、轮转顺序或平均时钟，明确所选候选不代表每击都会使用它。"
            )
        if original["overridden_by_preview"]:
            notes.append("明确输入的前/后摇仅覆盖逐击情景预览，不改变上述原件段时长参考。")
        if stream.get("temporary_attack_speed"):
            notes.append("此表按所列输入周期计算；期间变速的每次取样与实际中途重算时钟未核验。")
        budget = parts.get("wait_budget")
        if budget is not None:
            wait_rows = [
                metric(prefix + "_grid", "现有预览网格", budget["grid_fps"], "帧/秒"),
                metric(prefix + "_origin", "模型参考起点", budget["reference_origin_frame"], "帧"),
                metric(prefix + "_horizon", "声明计算窗口终点", budget["reference_horizon_frames"], "帧"),
            ]
            for index, case in enumerate(budget["conditional_budgets"]):
                condition = "开始段门成立" if case["first_attack_condition"] else "开始段门不成立"
                key = prefix + "_wait_" + str(index)
                for part, label in (("begin", "开始段"), ("oneshot", "主体段"), ("end", "结束段")):
                    segment = next(s for s in case["segments"] if s["segment"] == part)
                    wait_rows.append(
                        metric(
                            key + "_" + part,
                            condition + "：" + label + "等待预算",
                            segment["wait_ticks"],
                            "次恢复",
                        )
                    )
                wait_rows.extend(
                    [
                        metric(
                            key + "_total", condition + "：分段等待合计", case["total_wait_ticks"], "次恢复"
                        ),
                        metric(
                            key + "_spent",
                            condition + "：窗口内已消耗等待",
                            case["spent_wait_ticks"],
                            "次恢复",
                        ),
                        metric(
                            key + "_remaining",
                            condition + "：窗口末未执行预算",
                            case["remaining_wait_ticks"],
                            "次恢复",
                        ),
                        metric(
                            key + "_discarded",
                            condition + "：声明中断取消预算",
                            case["discarded_wait_ticks_due_to_declared_interruption"],
                            "次恢复",
                        ),
                        metric(
                            key + "_pending",
                            condition + "：窗口末仍待等待",
                            case["pending_wait_ticks_at_window_end"],
                            "次恢复",
                        ),
                        metric(
                            key + "_complete",
                            condition + "：窗口内等待完成",
                            case["reference_completion_inside_window"],
                        ),
                        metric(
                            key + "_cut",
                            condition + "：声明中断位置",
                            case["declared_interruption_frame"],
                            "帧",
                        ),
                        metric(
                            key + "_resume",
                            condition + "：声明中断后的重新开始候选",
                            case["reference_resume_candidate_frame"],
                            "帧",
                        ),
                    ]
                )
            wait_rows.extend(
                [
                    metric(
                        prefix + "_actual_delta",
                        "客户端实际步长",
                        budget["actual_delta_play_time_seconds"],
                        "秒",
                    ),
                    metric(prefix + "_actual_resume", "客户端实际恢复相位", budget["actual_resume_phase"]),
                ]
            )
            wait_notes = [
                "以下以参考链在模型起点已开始为条件；实际取得目标/开始仍未知，不保证供靶空窗中会产生这条链。",
                "已开始参考链的等待与通用逐击预览分列；移动声明可能改变逐击供靶，但不证明协程取消或原生状态重入。",
                "等待采用当前源浮点重载的最近整数/中点取偶，调用时至少1次；每段分别求预算，未对合计秒数向上取整。",
                "30Hz为本应用现有预览网格参数，客户端实际delta、调度支路和起点未知；等待完成不等于实际首击或技能结束。",
                "只有已声明interrupt_windows在本模型中取消本次参考链；移动/目标空窗均不清除等待、不证明FSM重入，也不重开firstAttack门。",
                "取消等待并不证明原动画或伤害事件已停止；实际回调与完整技能结束仍未知。",
                "中断后的未执行预算已取消，不接着等待；重新开始候选只表示声明中断结束且移动区间允许新参考链，实际重启/目标获取/动作与门状态未知。",
                "窗口边界遵守[开始帧,结束帧)：边界耗尽的等待不代表窗口内已发生回调；各段播放速度保持所列输入周期的条件。",
            ]
            if budget["movement_windows"]:
                wait_notes.append(
                    "所给移动窗口保留在结果中：其实际状态切换与ClearCoroutine触发缺少绑定，不自动取消已开始的等待。"
                )
            if budget["target_windows"] is not None:
                wait_notes.append(
                    "所给供靶空窗保留在结果中：短空窗可能仍停留AttackState，不能按空窗长短指定首门。"
                )
            sections.append(
                section(
                    "three_part_wait_" + str(len(seen_parts)), "三段等待与声明窗口预算", wait_rows, wait_notes
                )
            )
        sections.append(
            section("three_part_animation_" + str(len(seen_parts)), "三段动作条件参考", rows, notes)
        )
