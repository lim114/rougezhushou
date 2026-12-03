"""Capability-based report: an absent mechanism has no section or placeholder.

These presentation metrics consume the public numeric estimate. DP rules are
explicit per skill: a blackboard 'cost' is not necessarily generated DP.
"""

import re

from rouge.core.formatting import metric, section
from rouge.data_ref.catalog import catalog

from .context import event_clock_reference_sections as event_clock_reference_sections
from .context import output_domain_comparison_sections, readable_description
from .context import reproducible_context_sections as reproducible_context_sections
from .environment import add_environment, add_team_references
from .opening import add_module_details, add_skill_overview
from .output import add_attack_output, add_totals, fee_section
from .output import (
    current_output_breakdown_sections as current_output_breakdown_sections,
)
from .output import has_damage as has_damage
from .output import has_healing as has_healing
from .references import add_attack_references, add_phase_references
from .references import river_reference_sections as river_reference_sections
from .relics import add_deployment, add_skill_effects, add_tokens_and_control
from .summons import add_modules_and_summons, add_neural_references
from .timing import add_timing


def build_report(scenario, result):
    op = scenario["operator"]
    number = scenario["skill"]
    p = catalog()["operators"][op]
    if op == "char_110_deepcl" and type(scenario.get("summon_count")) is str:
        # Combat.plan already validated this finite, nonnegative integer string.
        scenario = {**scenario, "summon_count": int(float(scenario["summon_count"]))}
    source = p["skills"][number - 1]["levels"][scenario.get("skill_rank", 10) - 1]
    bb = source["values"]
    estimate = result["estimate"]
    skill = estimate["skill"]
    sections = []
    add_module_details(result, sections)
    mode, shu_sp, nonrepeat = add_skill_overview(skill, source, sections, result, estimate)
    add_timing(result, skill, sections, shu_sp, op)
    windowed = add_attack_output(estimate, skill, sections, mode, op, number, result, scenario, nonrepeat)
    add_attack_references(result, sections)
    add_phase_references(result, sections, scenario)
    add_modules_and_summons(result, sections)
    neural_reference = add_neural_references(result, sections)
    from rouge.data_ref.river_effects import RELIC_ID
    from rouge.data_ref.river_effects import reference as river_reference

    if any(record.get("id") == RELIC_ID for record in result.get("relic_resolution", {}).get("records", [])):
        lifecycle = (neural_reference or {}).get("lifecycle_reference") or river_reference()
        sections.extend(river_reference_sections(lifecycle))
    add_totals(result, neural_reference, sections, op, number, skill, windowed, scenario, nonrepeat)
    fee = fee_section(scenario, bb, skill)
    if fee:
        sections.insert(1, fee)
    add_skill_effects(op, number, bb, sections, scenario, result, source, p)
    features = add_deployment(result, sections)
    add_tokens_and_control(result, sections, scenario, features)
    environment = add_environment(result, sections)
    add_team_references(environment, sections, result)
    from rouge.engine.panel_native_bridge import report_section as native_panel_section

    native_panel = native_panel_section(result)
    if native_panel is not None:
        sections.append(native_panel)
    sections.extend(current_output_breakdown_sections(result))
    sections.extend(reproducible_context_sections(scenario, result))
    sections.extend(event_clock_reference_sections(scenario, result))
    sections.extend(output_domain_comparison_sections(scenario, result))
    report = {
        "schema_version": 2,
        "operator": {"id": op, "name": p["name"], "profession": p["profession"]},
        "skill_number": number,
        "skill_rank": scenario.get("skill_rank", 10),
        "mode": mode,
        "sections": sections,
    }
    from rouge.data_ref.module_source_reference import (
        REFERENCE_KEY,
        SECTION_ID,
        module_source_notes,
        selected_module_reference,
    )

    reference = selected_module_reference(p, scenario, result, sections)
    if reference:
        report[REFERENCE_KEY] = reference
        sections.append(
            section(
                SECTION_ID,
                "所选模组 · 原件资料与覆盖边界",
                notes=module_source_notes(reference, sections, readable_description),
            )
        )
    resolution = result.get("relic_resolution", {})
    if resolution.get("complete") is False:
        # Keep the calculator's supported partial values; qualify them at the
        # shared report boundary rather than guessing missing effect layers.
        report["relic_coverage"] = {
            "status": "partial",
            "complete_result": None,
            "numeric_scope": "confirmed_effects_reference",
            "warnings": list(dict.fromkeys(resolution["warnings"])),
        }
        sections.insert(
            0,
            section(
                "relic_coverage",
                "藏品计算范围",
                [metric("complete_result", "包含全部所选藏品的完整结果", None)],
                [
                    "以下属性、伤害、治疗与技能时间仅供参考：只计入本次已确认并支持的效果。",
                    "未计入的效果可能改变结果；参考值不是完整总量，也不保证是最低值。",
                    "本提示不表示每项数值都受影响；未逐项确认的影响范围不作推断。",
                    *report["relic_coverage"]["warnings"],
                ],
            ),
        )
        for block in sections:
            if block["id"] in ("timing", "skill_stats", "damage", "healing"):
                block["title"] += " · 已计效果参考"
    return report


def format_report(result, *, technical=False):
    estimate = result["estimate"]
    report = result["report"]
    stats = estimate["base_stats"]
    training = estimate["training"]

    def number(value):
        if value is None:
            return "未知"
        if isinstance(value, str):
            return value
        return f"{value:,.2f}".rstrip("0").rstrip(".")

    sources = []

    def phrase(text):
        text = str(text)
        replacements = {
            "DPS/HPS": "每秒伤害 / 每秒治疗",
            "DPS": "每秒伤害",
            "HPS": "每秒治疗",
            "30Hz": "30帧/秒",
            "timing.sp_events.initial": "初动阶段事件表",
            "timing.sp_events.cycle": "本轮周期事件表",
            "projectile_delay_time": "档案弹道延迟参数",
            "attack@interval": "档案连击间隔参数",
        }
        for key, value in replacements.items():
            text = text.replace(key, value)
        text = re.sub(r" (?=每秒伤害|每秒治疗)", "", text)
        # Enum labels are presentation only; the numeric source and debug JSON stay intact.
        text = re.sub(
            r"\b(?:NORMAL|ELITE|BOSS|FOUR_STAR)\b",
            lambda m: {"NORMAL": "普通", "ELITE": "精英", "BOSS": "领袖", "FOUR_STAR": "紧急"}[m.group()],
            text,
        )
        if technical:
            return text
        # Translate this verified condition only; unknown script keys stay opaque.
        text = re.sub(r"(?<![\w:.\[\]@])emergency_hire(?![\w:.\[\]@])", "应急招募来源", text)
        for url in re.findall(r"https?://[^\s；，。<>）]+", text):
            if url not in sources:
                sources.append(url)
        text = re.sub(r"\s*原生算术证明[:：]\s*[0-9a-f]{64}", "", text)
        text = re.sub(r"\s*(?:来源|定点资料)[:：]\s*https?://[^\s；，。<>）]+", "", text)
        text = re.sub(r"https?://[^\s；，。<>）]+", "（来源见技术资料）", text)
        # An opaque script key has no proven mechanism name. Keep the gap, not
        # an invented translation; original warning strings remain in debug.
        text = re.sub(
            r"\b[A-Za-z][A-Za-z0-9_]*_[A-Za-z0-9_]+(?::[A-Za-z0-9_@\[\].-]+)?(?![A-Za-z0-9_])",
            "未核验配置（原文见技术资料）",
            text,
        )
        text = re.sub(r"(未核验配置（原文见技术资料）[、；]){2,}", "多项未核验配置（原文见技术资料）、", text)
        return text.strip()

    def render(row):
        value = row["value"]
        unit = row["unit"]
        if row.get("range"):
            bounds = row["range"]
            return (
                phrase(row["label"])
                + f"：{bounds['lower']:.2f}–{bounds['upper']:.2f} "
                + unit
                + "（相位范围）"
            )
        if row.get("reason"):
            return phrase(row["label"] + "：" + row["reason"])
        shown = f"{value:.2f}" if value is not None and unit == "秒" else number(value)
        return phrase(row["label"] + "：" + shown + (" " + unit if value is not None and unit else ""))

    professions = {
        "pioneer": "先锋",
        "warrior": "近卫",
        "tank": "重装",
        "sniper": "狙击",
        "caster": "术师",
        "medic": "医疗",
        "support": "辅助",
        "special": "特种",
    }
    modes = {
        "infinite": "无限持续",
        "passive": "常驻被动",
        "switch": "切换模式",
        "once": "整场限用一次",
        "once_deploy": "结束后退场",
        "deployment": "部署触发，无原地回转",
        "triggered_ammo": "布子弹药",
        "ammo": "攻击弹药",
        "next_attack": "强化/替代下次攻击",
        "instant": "瞬时触发",
        "timed": "有限持续",
    }
    rank = report["skill_rank"]
    rank_text = f"{rank}级" if rank <= 7 else f"7级 · 专精{rank - 7}"
    partial_relics = report.get("relic_coverage", {}).get("status") == "partial"
    lines = [
        report["operator"]["name"] + " · " + professions.get(report["operator"]["profession"], "职业未确认"),
        "计算状态：" + ("支持范围内估算" if estimate["complete"] else "不完整（部分条件待补充）"),
        "",
        "【培养信息】",
        f"精英 {training['elite']} · 等级 {training['level']} · 潜能 {training['potential']} · 信赖加成进度 {training['trust']}%",
        "",
        "【预计属性】",
        "已计入适用的天赋与藏品。",
        f"生命值：{number(stats['hp'])}    攻击力：{number(stats['attack'])}",
        f"防御：{number(stats['defense'])}    法抗：{number(stats['resistance'])}",
        f"再部署时间：{stats['redeploy_seconds']:.2f} 秒    阻挡数：{number(stats['block_count'])}",
        f"攻速：{number(stats.get('attack_speed_reference', stats['attack_speed']))}（游戏数值单位，基础 100）"
        + (
            f"；攻击间隔使用攻速 {number(stats['attack_speed'])}（10–600 范围，面板攻速保留实际值）"
            if stats.get("attack_speed_reference", stats["attack_speed"]) != stats["attack_speed"]
            else ""
        ),
        "",
        "【当前技能】",
        f"{estimate['skill']['name']} · {rank_text} · {modes.get(report['mode'], '技能模式未确认')}",
    ]
    if partial_relics:
        lines[lines.index("【预计属性】")] = "【已计效果下的属性参考】"
        lines.insert(
            2, "藏品尚未计全：完整结果未知。以下数值仅作已计效果参考，不是完整总量，也不保证是最低值。"
        )
    enemy = result.get("run_resolution", {}).get("enemy", {})
    if enemy.get("enemy_id") == "enemy_2148_shorbb":
        lines.insert(
            1,
            "输出口径：固定行动模式与统一来源列的测试情景。"
            if enemy.get("type_factors")
            else "输出口径：源阶方阶段/来源列未确认，以下是未套用自身减伤的参考，不能当作实际伤害。",
        )
    explanations = []
    for block in report["sections"]:
        notes = list(dict.fromkeys(phrase(note) for note in block["notes"]))
        notes = [note for note in notes if note]
        if block["metrics"]:
            lines.extend(
                ["", "【" + phrase(block["title"]) + "】", *[render(row) for row in block["metrics"]]]
            )
            if notes:
                explanations.append((phrase(block["title"]), notes))
        elif notes:
            lines.extend(["", "【" + phrase(block["title"]) + "】", *["• " + note for note in notes]])
    if explanations:
        lines.extend(["", "【计算说明】"])
        for title, notes in explanations:
            lines.extend([title + "：", *["• " + note for note in notes]])
    notes = []
    for note in estimate["notes"]:
        if note.startswith("周期 DPS/HPS 包含"):
            note = "周期平均指标包含技能与结束后充能阶段；各指标仅在相应能力存在时显示。"
        if not has_healing(report["operator"]["id"], report["skill_number"]):
            note = note.replace("单目标持续存活、供靶/满额受疗情景", "单目标持续存活、供靶情景")
        notes.append(phrase(note))
    lines.extend(
        [
            "",
            "【待确认与适用范围】",
            "情景范围：" + phrase(estimate["scenario_scope"]),
            *["• " + note for note in dict.fromkeys(notes) if note],
            *["• " + phrase(warning) for warning in dict.fromkeys(estimate["warnings"])],
        ]
    )
    if not technical and sources:
        lines.append("资料引用已保留；勾选“显示技术资料”可查看完整来源。")
    if technical:
        lines.extend(
            [
                "",
                "【技术资料】",
                "干员标识：" + report["operator"]["id"],
                "技能序号：" + str(report["skill_number"]) + "；内部等级：" + str(rank),
                "模式字段：" + report["mode"],
                "显示用语：每秒伤害＝DPS；每秒治疗＝HPS；普通/精英/领袖＝NORMAL/ELITE/BOSS；紧急关卡＝FOUR_STAR。",
                "档案字段：弹道延迟＝projectile_delay_time；连击间隔＝attack@interval。字段存在不代表完成实机校准。",
                "完整计算输入和原始指标可在“结构化计算数据（调试）”查看。",
            ]
        )
    if technical and report.get("selected_module_source_reference"):
        from rouge.data_ref.module_source_reference import technical_source_trace

        lines.extend(["", technical_source_trace(report["selected_module_source_reference"])])
    return "\n".join(lines)
