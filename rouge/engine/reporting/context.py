import math
import re

from rouge.core.formatting import metric, section
from rouge.data_ref.catalog import catalog
from rouge.engine.operator_engine import selected_talents

from .output import has_damage, has_healing


def readable_description(description, values):
    def substitute(match):
        key, style = match.group(1), match.group(2)
        if key not in values:
            return "未确认"
        value = values[key]
        return f"{value * 100:g}%" if style and "%" in style else f"{value:g}"

    text = re.sub(r"\{([^}:]+)(?::([^}]+))?\}", substitute, description or "")
    return re.sub(r"<[^>]+>", "", text).replace("\\n", "\n").strip()


def mechanism_sections(scenario, result, source, profile):
    op = scenario["operator"]
    number = scenario["skill"]
    bb = source["values"]
    stats = result["estimate"]["base_stats"]
    components = result.get("components", [])
    blocks = []
    text = readable_description(source["description"], bb)
    clauses = [c.strip() for c in re.split("[；\n]", text) if c.strip()]
    protection = [
        c
        for c in clauses
        if any(
            word in c
            for word in ("屏障", "护盾", "闪避", "庇护", "减伤", "伤害减免", "伤害抗性", "防御力", "生命上限")
        )
    ]
    if protection:
        rows = []
        if op == "mechanist" and number == 2:
            rows = [
                metric("body_barrier", "本体每层屏障耐久", stats["hp"] * bb["hp_ratio"], "伤害吸收量"),
                metric("barrier_ratio", "屏障相对各自生命上限", bb["hp_ratio"] * 100, "%"),
            ]
        elif op == "silverash" and number == 1:
            rows = [
                metric(
                    "recipient_barrier",
                    "指定干员部署后屏障",
                    stats["hp"] * bb["svash2_s_1[deck].shield"],
                    "伤害吸收量",
                )
            ]
        elif op == "char_4228_closur" and number == 1:
            rows = [metric("shield_layers", "援军护盾层数", bb["shield_cnt"], "层")]
        shields = any(word in text for word in ("屏障", "护盾"))
        title = "屏障与防护" if shields else "生存与防护"
        note = (
            "护盾/屏障是防护，不计入直接治疗；未推定实战吸收总量或有效覆盖率。"
            if shields
            else "防护效果来自当前技能资料，未推定实战承伤与有效覆盖率。"
        )
        blocks.append(section("protection", title, rows, protection + [note]))
    controls = [
        c
        for c in clauses
        if any(
            word in c
            for word in (
                "眩晕",
                "晕眩",
                "停顿",
                "迟钝",
                "束缚",
                "寒冷",
                "冻结",
                "战栗",
                "浮空",
                "失重",
                "隐匿",
                "脆弱",
                "虚弱",
                "沉默",
            )
        )
    ]
    if controls:
        blocks.append(
            section(
                "control",
                "控制与状态",
                notes=controls
                + ["这里是当前等级技能资料，实际控制时长/覆盖率取决于免疫、命中和时序，尚未统一模拟。"],
            )
        )
    talents, _ = selected_talents(profile, scenario)
    descriptions = [
        readable_description(t.get("description"), t["values"]) for t in talents if t.get("description")
    ]
    summon_words = ("触手", "援军", "结构性原理", "魂灵之影", "浮游单元", "协同丹增")
    summoned = [c for c in components if any(word in c["name"] for word in summon_words)]
    source_summons = [c for c in clauses + descriptions if any(word in c for word in summon_words)]
    if (
        summoned
        or source_summons
        or op in ("char_328_cammou", "char_1038_whitw2")
        or (op == "silverash" and number == 3 and scenario.get("cooperative"))
    ):
        rows = (
            [
                metric(
                    "summon_damage",
                    "当前情景召唤/协同分项伤害",
                    None
                    if any("actual_total" in c and c["actual_total"] is None for c in summoned)
                    else sum(c["total"] for c in summoned),
                )
            ]
            if summoned
            else []
        )
        if op == "char_110_deepcl":
            from rouge.engine.summons import token_concurrent_limit

            rows[0:0] = [
                metric("summon_count", "参与测算触手数（局外假设）", scenario.get("summon_count", 1), "个"),
                metric(
                    "concurrent_limit",
                    "触手同时在场上限",
                    token_concurrent_limit(profile, scenario, "token_10001_deepcl_tentac"),
                    "个",
                ),
            ]
        blocks.append(
            section(
                "summons",
                "召唤与协同",
                rows,
                source_summons
                + [
                    "召唤/协同伤害如已计入总伤，不再重复相加；没有独立模型或已确认触发的数据不会补成确定输出。"
                ],
            )
        )
    regeneration = [
        c for c in components if c.get("damage_type") == "regeneration" and c.get("per_hit", 0) > 0
    ]
    if regeneration or (op == "char_110_deepcl" and number == 1):
        if op == "char_110_deepcl":
            factor = result.get("relic_regeneration_multiplier", 1)
            rows = [
                metric(
                    "per_token_rate",
                    "每只触手生命回复速度",
                    None if factor is None else bb["hp_recovery_per_sec"] * factor,
                    "生命/秒",
                ),
                metric(
                    "all_tokens_rate",
                    "所选触手合计回复速度",
                    None
                    if factor is None
                    else bb["hp_recovery_per_sec"] * factor * scenario.get("summon_count", 1),
                    "生命/秒",
                ),
            ]
        elif any("nominal_duration_reference_seconds" in c for c in regeneration):
            rows = [
                metric(
                    "nominal_regeneration",
                    "名义持续参数下生命回复条件参考",
                    sum(c["total"] for c in regeneration),
                    "生命",
                ),
                metric(
                    "window_regeneration",
                    "实际情景生命回复总量",
                    None
                    if any(c.get("actual_total", 0) is None for c in regeneration)
                    else sum(c["total"] for c in regeneration),
                    "生命",
                ),
            ]
        else:
            rows = [
                metric(
                    "window_regeneration",
                    "当前情景生命回复总量",
                    sum(c["total"] for c in regeneration),
                    "生命",
                )
            ]
        if result.get("relic_regeneration_multiplier", 1) is None:
            for row in rows:
                row["value"] = None
            if regeneration:
                rows.append(
                    metric(
                        "known_regeneration",
                        "未计待核倍率的回复小计",
                        sum(c["total"] for c in regeneration),
                        "生命",
                    )
                )
        notes = ["生命回复独立于直接治疗 HPS，不扣当前生命已满导致的无效回复。"]
        if op == "char_110_deepcl" and number == 1:
            notes.append(
                "以上为所选触手持续在场且技能回复持续覆盖时的速度参考，包含本次采用的生命回复效果倍率；实际在场、回复首跳和结束尚未核验，实际回复总量未知。"
            )
        blocks.append(section("regeneration", "生命回复", rows, notes))
    elementary = [c for c in components if c.get("damage_type") in ("elemental", "buildup")]
    if elementary:
        buildup = op == "char_1042_phatm2" or (op == "char_4204_mantra" and number in (1, 2))
        rows = []
        notes = []
        if buildup:
            binding_unknown = any(
                result.get(key, {}).get("affected_damage_phases", {}).get("window", False)
                for key in ("neural_s1_reference", "neural_incoming_reference")
            )
            rows = [
                metric(
                    "potential_buildup",
                    "潜在损伤积累",
                    None
                    if binding_unknown
                    else sum(c["total"] for c in elementary if c["damage_type"] == "buildup"),
                    "损伤值",
                ),
                metric(
                    "bursts",
                    "当前情景损伤爆发次数",
                    None
                    if any(
                        result.get(key, {}).get("affected_damage_phases", {}).get("window")
                        for key in (
                            "neural_incoming_reference",
                            "neural_s1_reference",
                            "neural_skill_reference",
                            "neural_bait_reference",
                        )
                    )
                    else sum(c["hits"] for c in elementary if c["name"] == "神经损伤爆发"),
                    "次",
                ),
            ]
            notes.append("潜在积累未扣除爆发冷却暂停；不是敌人生命伤害。")
        partial = bool(result.get("known_damage_subtotals"))
        rows.append(
            metric(
                "elemental_damage",
                "已建模元素伤害小计" if partial else "当前情景元素伤害",
                sum(c["total"] for c in elementary if c["damage_type"] == "elemental"),
            )
        )
        partial_note = (
            "目标普通攻击次数没有事件时刻，未生成堕梦损伤事件或实际爆发序列；法伤小计独立保留。"
            if result.get("neural_incoming_reference")
            else "束缚倍率首次生效与刷新尚未核验；法伤小计不含未知的神经爆发，损伤基础参考没有套用束缚倍率。"
            if result.get("neural_s1_reference")
            else "已计小计不含未排程的持续损伤及受其影响而未知的神经爆发；当前积累仅列直接来源。"
            if result.get("neural_skill_reference")
            else "诱饵持续效果与受其影响的神经爆发未排程；当前积累与元素小计仅列已排程的本体来源。"
            if result.get("neural_bait_reference")
            else "元素伤害已在已建模伤害小计中计入；不含未排程的河谷持续伤害。"
        )
        blocks.append(
            section(
                "elemental",
                "元素机制",
                rows,
                notes + [partial_note if partial else "元素伤害已在总伤中计入，不再相加。"],
            )
        )
    ammo = bb.get("attack@trigger_time", bb.get("trigger_time"))
    if source["duration_type"] == "AMMO" and ammo is not None:
        blocks.append(
            section(
                "ammo",
                "弹药机制",
                [metric("ammo", "完整技能弹药/触发数", ammo, "次")],
                [
                    "这是触发资源数量，不自动等于命中次数；破屏、布子或多连击的实际消耗规则以当前技能资料为准。"
                ],
            )
        )
    if descriptions:
        blocks.append(
            section(
                "talents",
                "当前已解锁天赋资料",
                notes=descriptions + ["仅列当前身份/培养/模组适用的资料；已量化范围与未覆盖项见估算状态。"],
            )
        )
    blocks.append(section("mechanics", "技能机制（当前等级资料）", notes=[text]))
    return blocks


def reproducible_context_sections(scenario, result):
    """Display declared conditions and already resolved targets, without validation."""
    skill = result["estimate"]["skill"]
    timing = scenario.get("timing", {})
    timing = timing if isinstance(timing, dict) else {}

    def scalar(value):
        return value if type(value) in (int, float, str) else None

    rows = [
        metric(
            "timing_mode",
            "计算时序口径",
            "30帧/秒事件参考" if result.get("timing", {}).get("mode") == "frames" else "连续供靶参数参考",
        ),
        metric("window", "本次采用的观察窗口", skill.get("window_seconds"), "秒"),
    ]
    if "window_seconds" in scenario:
        raw = scalar(scenario["window_seconds"])
        rows.append(
            metric("declared_window", "声明的观察窗口", str(raw) + " 秒" if raw is not None else None)
        )
    enemy = result.get("run_resolution", {}).get("enemy")
    if isinstance(enemy, dict):
        stats = enemy.get("stats", {})
        rows.extend(
            [
                metric("target_source", "目标属性来源", "所选关卡敌人资料及已接入修正"),
                metric("enemy_defense", "目标防御参考", stats.get("def")),
                metric("enemy_resistance", "目标法抗参考", stats.get("magicResistance")),
            ]
        )
    else:
        rows.extend(
            [
                metric("target_source", "目标属性来源", "手动情景输入参考"),
                metric("enemy_defense", "当前情景防御参考", scalar(scenario.get("enemy_defense", 0))),
                metric("enemy_resistance", "当前情景法抗参考", scalar(scenario.get("enemy_resistance", 0))),
            ]
        )
    notes = [
        "这里复述当前报告情景或已返回的目标资料；不改变输入、输出或时序，也不证明当前游戏面板。",
        "手动情景字段可能已经过既有预处理；本表不额外声称保留了修正前原输入或完整实际消费记录。",
        "目标生命参考不用于截断攻击；这些条件不提供实际击杀时间。",
    ]
    if scenario.get("timing_mode", "frames") == "continuous":
        notes.append("连续模式保持既有参数参考；正供靶、移动和打断区间不在此转换为帧事件，也不据此推算空转。")

    def shown(value):
        if type(value) is int or type(value) is float and math.isfinite(value):
            try:
                return str(value)
            except (ValueError, OverflowError):
                return "未确认"
        if type(value) is str:
            return value
        return "未确认"

    def condition_lines(options, prefix):
        found = []
        for key, label in (
            ("target_windows", "敌方可获取区间"),
            ("movement_windows", "移动区间"),
            ("interrupt_windows", "打断区间"),
            ("initial_target_windows", "初动敌方可获取区间"),
            ("initial_movement_windows", "初动移动区间"),
            ("initial_interrupt_windows", "初动打断区间"),
        ):
            if key not in options:
                continue
            value = options[key]
            if isinstance(value, list):
                if not value:
                    text = "明确为空"
                elif all(isinstance(pair, (list, tuple)) and len(pair) == 2 for pair in value):
                    text = "；".join("[" + shown(pair[0]) + ", " + shown(pair[1]) + ") 秒" for pair in value)
                else:
                    text = "未确认"
            else:
                text = "未确认"
            found.append(prefix + label + "：" + text + "。")
        for key, label, unit in (
            ("target_disappears_seconds", "当前目标生命周期终点", "秒"),
            ("projectile_travel_seconds", "手动弹道延迟", "秒"),
            ("windup_frames", "前摇预览", "帧"),
            ("recovery_frames", "后摇预览", "帧"),
            ("start_delay_frames", "起始延迟预览", "帧"),
            ("post_skill_lock_frames", "技能结束硬直预览", "帧"),
            ("sp_lockout_extra_seconds", "额外阻回预览", "秒"),
        ):
            if key in options:
                found.append(prefix + label + "：" + shown(options[key]) + " " + unit + "。")
        return found

    notes.extend(condition_lines(timing, "本体声明 · "))
    active_units = {
        stream.get("unit")
        for key in ("streams", "recharge_streams")
        for stream in result.get("timing", {}).get(key, [])
        if isinstance(stream, dict)
    }
    unit_scenarios = result.get("timing", {}).get("unit_scenarios", [])
    active_units.update(record["unit"] for record in unit_scenarios)
    units = timing.get("units", {})
    if isinstance(units, dict):
        tokens = catalog()["operators"][scenario["operator"]].get("tokens", {})
        for identity, options in units.items():
            if identity not in active_units or not isinstance(options, dict):
                continue
            name = tokens.get(identity, {}).get("name") or "独立单位"
            if scenario.get("timing_mode", "frames") == "continuous":
                options = {
                    k: v for k, v in options.items() if k in ("target_windows", "target_disappears_seconds")
                }
            notes.extend(condition_lines(options, name + "声明 · "))
    for record in unit_scenarios:
        name = (
            catalog()["operators"][scenario["operator"]].get("tokens", {}).get(record["unit"], {}).get("name")
            or "独立单位"
        )
        source = {
            "unit": "单位自身声明",
            "owner": "继承本体声明",
            "unspecified": "未声明，沿用既有无限生命周期参考",
        }[record["lifetime_source"]]
        scope = {"enemy": "敌方", "friendly": "友方"}[record["target_scope"]]
        note = name + "情景 · " + scope + "获取参考；目标生命周期来源：" + source + "。"
        if note not in notes:
            notes.append(note)
    if not any(key in timing for key in ("target_windows", "target_disappears_seconds")):
        notes.append("未声明敌方供靶或消失限制；沿用当前计算原有的连续供靶参考，不表示已观察到该条件。")
    notes.append("敌方供靶不等于友方受疗资格；独立单位采用自己的已声明情景，未声明的获取/命中脚本继续未知。")
    return [section("calculation_context", "本次计算条件", rows, notes)]


def event_clock_reference_sections(scenario, result):
    """Keep each stored stream and its fields separate; no clock reconstruction."""
    timing = result.get("timing", {})
    if timing.get("mode") != "frames":
        return []
    profile = catalog()["operators"][scenario["operator"]]
    tokens = catalog()["operators"][scenario["operator"]].get("tokens", {})
    blocks = []

    def sequence(stream, key):
        value = stream.get(key)
        if not isinstance(value, list) or not all(
            isinstance(item, (int, float)) and not isinstance(item, bool) and math.isfinite(item)
            for item in value
        ):
            return None
        return value

    for phase, key in (("当前情景", "streams"), ("本轮充能期", "recharge_streams")):
        for index, stream in enumerate(timing.get(key, [])):
            identity = stream.get("unit")
            name = (
                profile["name"] + "本体"
                if identity == scenario["operator"]
                else tokens.get(identity, {}).get("name") or "独立单位"
            )
            scope = {"enemy": "敌方获取参考", "friendly": "友方获取参考"}.get(
                stream.get("target_scope"), "获取来源未确认"
            )
            rows = [metric("target_scope", "获取来源", scope)]
            for field, label, unit in (
                ("start_frames", "攻击起始记录", "帧"),
                ("release_frames", "出手记录", "帧"),
                ("impact_frames", "窗口内命中帧记录", "帧"),
                ("times_seconds", "输出时间参考记录", "秒"),
                ("emitted_impact_frames", "已释放的潜在命中帧记录", "帧"),
                ("emitted_times_seconds", "已释放的潜在命中时间记录", "秒"),
            ):
                values = sequence(stream, field)
                rows.extend(
                    [
                        metric(
                            field + "_count", label + "数", len(values) if values is not None else None, "条"
                        ),
                        metric(field + "_first", label + "首项", values[0] if values else None, unit),
                        metric(field + "_last", label + "末项", values[-1] if values else None, unit),
                    ]
                )
            notes = [
                "各条记录照既有序列保留；同单位的多条流和同帧多事件不合并、不去重，也不换算成实际攻击次数。",
                "一条召唤物时序可供多只或零只单位的条件计算使用；记录数不证明真实在场数量或分项命中次数。",
                "已释放的潜在命中记录可晚于观察窗口；不自动加入窗口、技能阶段或本轮周期输出。",
                "输出时间与窗口内命中帧分别取自现有字段；部分完整施放路径的输出时间含尾段，不能据此改写窗口边界。",
                "缺失记录保持未知，明确空序列保留零条；首末项未知不伪造零秒事件。",
                "时刻为各自阶段的相对参考，不是游戏实测；本轮充能期不与当前情景合并成稳态时间线。",
            ]
            if (
                timing.get("phase_clock_unbound")
                or timing.get("parameter_clock_only")
                or timing.get("resource_and_damage_shared_clock") is False
            ):
                notes.append(
                    "当前技能阶段、获取/命中或资源时钟有未绑定部分；以下只展示已有局外/参数参考，实际时间和完整周期仍未知。"
                )
            if stream.get("known_animation") is False:
                notes.append("前后摇资料未齐；保留原计算的延迟首击参考，不补成原生动画绑定。")
            elif stream.get("known_animation") is not True:
                notes.append("动作参数资格未确认；数值记录不证明动画资料齐全或原生绑定。")
            blocks.append(
                section(
                    "event_clock_" + key + "_" + str(index),
                    phase + " · " + name + " · 时序记录 " + str(index + 1),
                    rows,
                    notes,
                )
            )
    return blocks


def output_domain_comparison_sections(scenario, result):
    """Expose existing phase/domain totals; never subtract phases or add sources."""
    op = scenario["operator"]
    number = scenario["skill"]
    skill = result["estimate"]["skill"]
    blocks = []
    for kind, enabled, total, phase, window, cycle, average, unit in (
        (
            "damage",
            has_damage(op, number),
            "total_damage",
            "phase_damage",
            "window_damage",
            "cycle_damage",
            "cycle_dps",
            "伤害",
        ),
        (
            "healing",
            has_healing(op, number),
            "total_healing",
            "phase_healing",
            "window_healing",
            "cycle_healing",
            "cycle_hps",
            "治疗",
        ),
    ):
        if not enabled:
            continue
        label = "伤害" if kind == "damage" else "潜在治疗"
        window_value = skill.get(window, result.get("total_damage") if kind == "damage" else None)
        rows = [
            metric("window_seconds", "观察窗口长度", skill.get("window_seconds"), "秒"),
            metric("window_total", "观察窗口" + label, window_value, unit),
            metric("cast_total", "完整本次施放" + label, skill.get(total), unit),
            metric("duration_seconds", "技能阶段长度", skill.get("duration_seconds"), "秒"),
            metric("phase_total", "技能阶段" + label, skill.get(phase), unit),
            metric("recharge_seconds", "本轮结束后充能长度", skill.get("recharge_seconds"), "秒"),
            metric("cycle_seconds", "本轮周期长度", skill.get("cycle_seconds"), "秒"),
            metric("cycle_total", "本轮周期" + label, skill.get(cycle), unit),
            metric("cycle_average", "本轮周期平均" + label, skill.get(average), unit + "/秒"),
        ]
        subtotal = result.get("known_" + kind + "_subtotals")
        if isinstance(subtotal, dict):
            for key, suffix in (
                (window, "观察窗口"),
                (total, "完整施放"),
                (phase, "技能阶段"),
                (cycle, "本轮周期"),
            ):
                if key in subtotal:
                    rows.append(metric("known_" + key, suffix + "已计部分", subtotal[key], unit))
        notes = [
            "各项直接读取既有结果，未知仍未知；本表不重新结算、相加或由差值反推充能期输出。",
            "完整施放按本次施放归属；技能阶段、观察窗口和本轮周期各有自己的截止边界。已释放尾段可使它们不同。",
            "本轮周期使用当前技能与结束后充能的既有计算；跨多轮稳态、残留和未绑定事件没有因此得到确认。",
            "已计部分只是受支持来源的小计，不能补成完整总量；独立生命回复、损伤积累和屏障仍采用各自口径。",
        ]
        if kind == "healing":
            notes.append("潜在治疗不扣过量治疗，不等于实际有效受疗。")
        blocks.append(section("output_domain_" + kind, label + "口径对照", rows, notes))
    return blocks
