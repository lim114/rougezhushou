from rouge.core.formatting import metric, section

from .context import readable_description


def add_module_details(result, sections):
    for reference in result.get("token_duration_references", []):
        state = reference["state"]
        notes = [
            "当前培养尚未解锁结构性原理。"
            if state == "locked"
            else "当前持续参数为无限；这不保证持续存活，仍可能死亡或撤退。"
            if state == "unlimited"
            else "显示部署后持续参数，实际在场时间尚未确认。",
            "无限仅适用于【沉沦者的黑流树海】、精二60级及以上的二/三阶模组；一阶仍用基础持续参数。",
            "实际部署完成、退场和存活时长未知；本参考不改变技能伤害或回转。",
        ]
        sections.append(
            section(
                "token_duration_" + reference["token_id"],
                reference["token_name"] + " · 持续参数参考",
                [metric("duration", "部署后持续参数", reference["duration_seconds"], "秒")],
                notes,
            )
        )
    mei_module = result.get("mei_airborne_module_reference")
    if mei_module:
        mei_static = result.get("mei_module_static_reference")
        module_notes = (
            mei_static["notes"]
            if mei_static
            else [
                "仅列当前已解锁新手侦探礼包的原表条件参数；本次未确认目标是否为空中单位。",
                "封存版本的原生特性附着路径和防御前组合层已核验；当前热更新、实际附着与空中条件未知，110%参数未计入当前伤害数值。",
                "当前伤害与攻击时钟保留默认预览；显式选择静态条件参考后才采用所声明条件。",
            ]
        )
        sections.append(
            section(
                "mei_airborne_module",
                "梅 MAR-X · 空中条件参数参考",
                [
                    metric("unlock_elite", "模组解锁精英阶段", mei_module["unlock_elite"]),
                    metric("unlock_level", "模组解锁等级", mei_module["unlock_level"]),
                    metric("module_level", "当前模组等级", mei_module["module_level"]),
                    metric(
                        "attack_scale",
                        "空中条件攻击倍率原参数",
                        mei_module["attack_scale_parameter"] * 100,
                        "%",
                    ),
                    metric("target_airborne", "当前目标空中条件", mei_module["actual_target_is_airborne"]),
                    metric(
                        "conditional_damage", "该特性实际条件伤害", mei_module["actual_conditional_damage"]
                    ),
                ],
                [
                    readable_description(
                        mei_module["trait_description"], {"atk_scale": mei_module["attack_scale_parameter"]}
                    ),
                    *module_notes,
                    result["complete_definition"],
                ],
            )
        )
        if mei_static:
            rows = [
                metric(
                    "motion_declaration",
                    "局外声明的当前 FLY_ONLY 条件",
                    mei_static["target_motion_declaration"],
                )
            ]
            for index, packet in enumerate(mei_static["packets"]):
                key = "packet_" + str(index) + "_"
                rows.extend(
                    [
                        metric(
                            key + "attack",
                            packet["name"] + " · 稳定攻击参考",
                            packet["source_attack_reference"],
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
                        metric(
                            key + "raw", packet["name"] + " · 减防前条件量", packet["selected_raw_packet"]
                        ),
                        metric(
                            key + "damage", packet["name"] + " · 单包条件伤害", packet["per_hit_reference"]
                        ),
                    ]
                )
                if packet["modeled_or_declared_count"] is not None:
                    rows.extend(
                        [
                            metric(
                                key + "count",
                                packet["name"] + " · 既有预览次数",
                                packet["modeled_or_declared_count"],
                                "次",
                            ),
                            metric(
                                key + "subtotal",
                                packet["name"] + " · 固定条件次数小计",
                                packet["conditional_count_damage_reference"],
                            ),
                        ]
                    )
                if packet["motion_unknown_candidates"]:
                    rows.extend(
                        [
                            metric(
                                key + "not_fly",
                                packet["name"] + " · 条件不成立候选",
                                packet["motion_unknown_candidates"][0],
                            ),
                            metric(
                                key + "fly",
                                packet["name"] + " · 条件成立候选",
                                packet["motion_unknown_candidates"][1],
                            ),
                        ]
                    )
            rows.extend(
                [
                    metric(
                        "static_subtotal",
                        "静态条件次数小计",
                        mei_static["conditional_count_damage_reference"],
                    ),
                    metric("actual_total", "完整实际技能伤害", None),
                    metric("actual_motion", "目标实际行动方式", None),
                    metric("actual_hit", "实际伤害发生时刻", None, "秒"),
                ]
            )
            sections.append(
                section(
                    "mei_module_static_reference",
                    "梅 MAR-X · 明确选择的静态单包条件",
                    rows,
                    mei_static["notes"],
                )
            )


def add_skill_overview(skill, source, sections, result, estimate):
    mode = skill.get(
        "mode",
        "ammo" if source["duration_type"] == "AMMO" else "instant" if source["duration"] <= 0 else "timed",
    )
    sections.append(
        section(
            "timing",
            "技能时序",
            [
                metric("initial", "预计初动", skill["initial_seconds"], "秒"),
                metric("duration", "持续时间", skill["duration_seconds"], "秒"),
                metric("cycle", "预计回转", skill["cycle_seconds"], "秒"),
                metric("recharge", "结束后充能", skill["recharge_seconds"], "秒"),
            ],
        )
    )
    shu_sp = result.get("shu_periodic_sp_reference")
    if shu_sp:
        sections.append(
            section(
                "shu_periodic_sp",
                "天有四时 · 周期技力待核验",
                [
                    metric("interval", "周期间隔原参数", shu_sp["interval_seconds_parameter"], "秒"),
                    metric("sp", "单次周期技力原参数", shu_sp["sp_per_pulse_parameter"], "技力"),
                    metric(
                        "natural_rate", "已计自然技力回复速度", skill["sp_recovery_per_second"], "技力/秒"
                    ),
                    metric("first_tick", "实际周期首跳", shu_sp["first_tick_seconds"], "秒"),
                ],
                [
                    "四岁编队条件由当前情景声明；原天赋培养门槛和攻击力加成保持。",
                    "4秒获得1点技力是周期原参数，不能当作每秒自然回复+0.25。",
                    "周期首跳、计时起点、重置和阻回期间归属尚未核验；未排周期事件，完整初动、充能与回转保持未知。",
                    "初始技力已足够时保留0秒就绪；敌方供靶或空观察窗口不取消这一独立友方技力来源。",
                ],
            )
        )
    received = [
        r
        for r in result.get("relic_resolution", {}).get("rules", [])
        if r["kind"] in ("received_sp", "event_sp") and not r.get("token_only")
    ]
    if received:
        from rouge.engine.sp_events import EVENT_TYPES

        outgoing = any(r["kind"] == "event_sp" for r in received)
        rows = [
            metric(
                "per_event_" + r["relic_id"] + "_" + r["event_type"],
                EVENT_TYPES[r["event_type"]] + " · 单次额外技力",
                r["value"],
                "技力",
            )
            for r in received
        ]
        notes = [
            "按明确事件表合并到初动、充能、回转及本轮周期输出；未折算成固定每秒技力。",
            "只计本体已确认的回调与次数；不从出手数、命中段数或总伤猜测归属，不为召唤物直接继承。"
            if outgoing
            else "受到攻击不自动等于受到伤害；元素损伤指损伤积累，不是元素生命伤害。",
            "同一时间可以是多次独立事件，事件表保留次数；缺失阶段不填零。",
        ]
        for phase, reference in estimate.get("sp_events", {}).items():
            label = "初动阶段" if phase == "initial" else "本轮周期"
            if reference["status"] == "not_needed":
                notes.append(label + "技力已足够，不要求额外事件表。")
            else:
                rows.append(
                    metric(phase + "_events", label + " · 明确事件数", reference["events_supplied"], "次")
                )
            if reference["ignored_blocked"]:
                rows.append(
                    metric(phase + "_blocked", label + " · 阻回期间丢弃", reference["ignored_blocked"], "次")
                )
            if outgoing:
                for kind, credit in reference.get("credited_by_type", {}).items():
                    rows.extend(
                        [
                            metric(
                                phase + "_" + kind + "_credited",
                                label + " · " + EVENT_TYPES[kind] + "已计入",
                                credit["events"],
                                "次",
                            ),
                            metric(
                                phase + "_" + kind + "_sp",
                                label + " · " + EVENT_TYPES[kind] + "有效额外技力",
                                credit["sp"],
                                "技力",
                            ),
                        ]
                    )
            if reference["status"] == "missing":
                notes.append(label + "事件表未确认，对应充能结果未知。")
        sections.append(
            section(
                "event_sp" if outgoing else "received_sp",
                "事件技力（局外情景）" if outgoing else "受击技力（局外情景）",
                rows,
                notes,
            )
        )
    nonrepeat = mode in (
        "infinite",
        "passive",
        "switch",
        "once",
        "once_deploy",
        "deployment",
        "triggered_ammo",
    )
    if nonrepeat and skill["cycle_seconds"] is None:
        sections[0]["metrics"][2]["reason"] = "不适用：" + (
            "依赖实际布子与耗弹" if mode == "triggered_ammo" else "没有原地固定重复回转"
        )
    if mode in ("infinite", "switch", "passive"):
        sections[0]["metrics"][1]["reason"] = "无限持续 / 常驻 / 切换状态，使用观察窗口"
    elif mode == "instant" and skill["duration_seconds"] == 0:
        sections[0]["metrics"][1]["reason"] = "瞬时触发"
    return mode, shu_sp, nonrepeat
