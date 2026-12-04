"""Read-only form projection for the shared local operator calculator."""
from collections import Counter
from typing import Annotated

import msgspec

from rouge.core.resources import DATA
from rouge.data_ref.catalog import catalog, operator_profiles, stage_previews
from rouge.data_ref.current_battle_reference import packet, stage_reference
from rouge.data_ref.knowledge_store import cached_table
from rouge.data_ref.operator_options import options_for
from rouge.data_ref.record_flags import active_record
from rouge.data_ref.relic_matching import mechanics
from rouge.data_ref.run_settings import config_data, difficulty_value
from rouge.data_ref.skill_cultivation import rank_label, select_rank
from rouge.engine.damage import calculate_damage
from rouge.engine.estimate import format_estimate
from rouge.engine.relic_history import apply_relic_history_notice
from rouge.engine.reporting import format_report, has_damage, has_healing
from rouge.ui.training_view import run_operator_metadata, select_training_view
from rouge.ui.view_catalog import ENEMY_TIERS, PROFESSIONS, portrait_record, relic_display_records


Seconds = Annotated[float, msgspec.Meta(ge=0, le=3600)]
Percent = Annotated[float, msgspec.Meta(ge=0, le=100)]


class DpsInputs(msgspec.Struct, forbid_unknown_fields=True):
    operator: str = ""
    skill: Annotated[int, msgspec.Meta(ge=1, le=3)] | None = None
    level: Annotated[int, msgspec.Meta(ge=1, le=90)] | None = None
    rank: Annotated[int, msgspec.Meta(ge=1, le=10)] | None = None
    rank_reference: str = ""
    apply_run_settings: bool = True
    stage: str = ""
    enemy: str = ""
    orb_mode: str = "unknown"
    defense: Annotated[float, msgspec.Meta(ge=0, le=100000)] = 0
    resistance: Percent = 0
    continuous_attacks: bool = True
    elapsed: Seconds = 0
    window_seconds: Seconds | None = None
    healing_targets: Annotated[int, msgspec.Meta(ge=0, le=100)] = 1
    options: dict[str, bool | int | float | None] = msgspec.field(default_factory=dict)


_BASELINE_SKILLS = {"kaltsit": 2, "silverash": 3, "mechanist": 1}
_CULTIVATION_LABELS = (
    ("elite", "精英阶段"), ("level", "等级"), ("potential", "潜能"), ("trust", "信赖"),
    ("module_id", "模组"), ("module_level", "模组阶段"),
)
_EXTRA_OPTIONS = {
    ("silverash", 3): [("cooperative", "协同攻击持续覆盖同一目标", False, 1),
                       ("preexisting_fragile", "全程计入技能脆弱", True, 1)],
    ("silverash", 2): [("activation_count", "银灰本体施放次数", 1, 100),
                       ("companion_attack", "受益者实际攻击", 1000, 100000),
                       ("deployment_stacks", "部署触发叠层", 0, 2)],
    ("mechanist", 2): [("shield_break_count", "本次破屏并命中当前目标的总次数", 0, 100),
                       ("skill_duration_seconds", "指定技能结束时间（秒，留空表示未知）", None, 3600)],
    ("mechanist", 3): [("charge_count", "命中目标的冲锋次数", 0, 100)],
}


def image(kind, identity):
    record = portrait_record(kind, identity)
    return record["file"] if record else ""


@cached_table
def operator_choices():
    implemented = catalog()["operators"]
    return [
        {"id": identity, "name": profile["name"], "profession": profile["profession"],
         "calculable": identity in implemented}
        for identity, profile in sorted(operator_profiles().items(), key=lambda item: item[1]["name"])
    ]


@cached_table
def stage_choices():
    source = packet()
    current = source["version"]["current"]["details"]["stages"] if source else {}
    choices = [
        {"id": identity, "name": record["name"] + (" · 紧急" if record["isElite"] else ""),
         "group": "当前关卡资料"}
        for identity, record in current.items()
        if "levels/" + record["levelId"].lower() + ".json" in source["inputs"]["levels"]
    ]
    choices.extend(
        {"id": identity, "name": record["name"] + (" · 紧急" if record["difficulty"] == "FOUR_STAR" else ""),
         "group": "更新前关卡档案"}
        for identity, record in catalog()["stages"].items()
        if identity not in current and identity in stage_previews()
    )
    return choices


def target_choices(identity, confirmed):
    choices = {row["id"]: row for row in stage_choices()}
    if identity not in choices:
        return []
    current = choices[identity]["group"] == "当前关卡资料"
    if current:
        source = confirmed if confirmed and confirmed["id"] == identity else stage_reference(identity)
        if source is None:
            return []
        records = source["enemies"]
    else:
        records = stage_previews()[identity]["possible_enemies"]
    counts = Counter((row["id"], row["level"]) for row in records)
    targets = []
    for index, row in enumerate(records):
        key = row["key"] if current else str(index)
        tier = ENEMY_TIERS.get(row.get("tier", row.get("level_type")), "类别待核对")
        label = f"{row['name']} · {tier}"
        if counts[row["id"], row["level"]] > 1:
            label += f" · 引用 {index + 1}"
        battle_target = {"stage_id": identity, "enemy_id": row["id"], "level": row["level"]}
        if current:
            battle_target.update(current_reference=key, source_identity=source["source_identity"])
        targets.append({"key": key, "name": label, "target": battle_target})
    return targets


def option_limit(key, maximum, profile, scenario, skill_row):
    if key == "healing_target_hp_ratio":
        from rouge.data_ref.susuro_healing import selected_trait
        if selected_trait(profile, scenario) is None:
            return None
    elif key == "guardian_healing_target_hp_ratio":
        from rouge.data_ref.guardian_healing import selected_trait
        if selected_trait(profile, scenario) is None:
            return None
    elif key == "mechanist_module_static_reference":
        from rouge.engine.mechanist_module_reference import qualification as qualified
        if not qualified(scenario)["qualified"]:
            return None
    elif key == "mei_module_static_reference":
        from rouge.engine.mei_module_static_reference import qualification as qualified
        if not qualified(scenario)["qualified"]:
            return None
    elif key == "haruka_module_target_static_reference":
        from rouge.data_ref.haruka_target_static_reference import qualification as qualified
        if not qualified(scenario)["qualified"]:
            return None
    if key == "summon_count" and scenario["operator"] == "char_110_deepcl":
        from rouge.engine.summons import token_concurrent_limit
        cap = token_concurrent_limit(profile, scenario, "token_10001_deepcl_tentac")
        return cap if cap is not None else 4
    if key == "healing_targets":
        operator, skill = scenario["operator"], scenario["skill"]
        if operator == "char_4202_haruka":
            from rouge.data_ref.haruka_healing_reference import conditional_input_limit
            return conditional_input_limit(profile, scenario, skill_row)
        if (operator, skill) in (("char_1037_amiya3", 1), ("kaltsit", 2)):
            return 100
        if (operator, skill) in (("char_2025_shu", 2), ("kaltsit", 3)):
            return 2
        return 1
    return maximum


def scenario_options(profile, scenario, skill_row, supplied):
    operator, skill = scenario["operator"], scenario["skill"]
    rows = [entry[:4] for entry in options_for(operator, skill) if entry[0] != "healing_targets"]
    rows.extend(_EXTRA_OPTIONS.get((operator, skill), ()))
    controls = []
    for key, label, default, maximum in rows:
        upper = option_limit(key, maximum, profile, scenario, skill_row)
        if upper is None:
            continue
        lower = 1 if key == "amiya_hit_targets" else .01 if key == "skill_duration_seconds" else 0
        kind = "checkbox" if type(default) is bool else "integer" if type(default) is int else "number"
        value = supplied.get(key, default)
        if kind == "checkbox":
            if type(value) is not bool:
                raise ValueError(label + "需要明确选择。")
        elif value is not None or default is not None:
            allowed = (int,) if kind == "integer" else (int, float)
            if type(value) not in allowed or not lower <= value <= maximum:
                raise ValueError(label + "超出可用范围。")
            value = min(value, upper)
        if value is not None:
            scenario[key] = value
        controls.append(dict(key=key, label=label, kind=kind, value=value, minimum=lower, maximum=upper,
                             optional=default is None))
    return controls


def relic_cards(records):
    cards = []
    seen = set()
    for record in records:
        if not record["applied"]:
            continue
        identity = record["id"]
        ref = mechanics()["char_buffs"].get(identity, {})
        relic_id = ref.get("relic_id", identity)
        if relic_id in seen:
            continue
        seen.add(relic_id)
        local = f"relic-icons/{relic_id}.png"
        path = local if (DATA / local).is_file() else relic_display_records().get(relic_id, {}).get("file", "")
        name = catalog()["relics"].get(relic_id, record)["name"]
        cards.append(dict(name=name, image=path))
    return cards


def present_damage_result(scenario, result):
    estimate = result["estimate"]
    operator, skill = scenario["operator"], scenario["skill"]
    return {
        "complete": estimate["complete"], "warnings": estimate["warnings"], "notes": estimate["notes"],
        "scope": estimate["scenario_scope"], "skill": estimate["skill"], "stats": estimate["base_stats"],
        "has_damage": has_damage(operator, skill), "has_healing": has_healing(operator, skill),
        "specified_window": "window_seconds" in scenario,
        "requested_window": scenario.get("window_seconds"),
        "sections": result["report"]["sections"], "text": format_estimate(result),
        "technical": format_report(result, technical=True),
        "relics": relic_cards(result["relic_resolution"]["records"]),
    }


class DpsCalculation:
    def __init__(self, run, account_view):
        self.run = run
        self.account_view = account_view

    def recruited(self):
        profiles = operator_profiles()
        return sorted(identity for identity, row in self.run.state["operators"].items()
                      if identity in profiles and active_record(row, "present") and row.get("scope") != "account")

    def calculate(self, inputs, confirmed=None):
        run = self.run
        config = run.state["config"]
        confirmed_id = confirmed["id"] if confirmed else ""
        target_stage = "" if inputs.stage == "manual" else inputs.stage or confirmed_id
        targets = target_choices(target_stage, confirmed)
        target = next((row["target"] for row in targets if row["key"] == inputs.enemy), None)
        payload = {
            "operator": inputs.operator, "stage": target_stage, "confirmed_stage": confirmed["name"] if confirmed else "",
            "targets": [{"key": row["key"], "name": row["name"]} for row in targets],
            "target_enemy": inputs.enemy if target else "",
            "source_orb": bool(target and target["enemy_id"] == "enemy_2148_shorbb"),
            "environment": self.environment(config, inputs.apply_run_settings),
        }
        if not inputs.operator:
            return {**payload, "message": "请选择干员；本局尚无招募记录时，可按职业查阅档案。"}
        profiles = operator_profiles()
        profile = profiles[inputs.operator]
        account = self.account_view(inputs.operator)
        member = run.state["operators"].get(inputs.operator)
        training = select_training_view(inputs.operator, account, member, profiles, catalog()["operators"],
                                        use_record_level=inputs.level is None)
        state = training["state"]
        fields = state.get("fields", {})
        elite = fields.get("elite", len(profile["phases"]) - 1)
        maximum = profile["phases"][elite]["max_level"]
        level = max(1, min(maximum, int(inputs.level or fields.get("level", maximum))))
        skills = [
            dict(id=index, name=f"S{index} · {row['levels'][-1]['name']}", image=image("skill", row["id"]))
            for index, row in enumerate(profile["skills"], 1) if row.get("unlock_elite", index - 1) <= elite
        ]
        available = [row["id"] for row in skills]
        preferred = inputs.skill or fields.get("selected_skill", _BASELINE_SKILLS.get(inputs.operator, 1))
        skill = preferred if preferred in available else next(iter(available), None)
        payload.update({
            "name": profile["name"], "portrait": image("operator", inputs.operator),
            "skills": skills, "skill": skill, "level": level, "level_max": maximum,
            "training": self.training_rows(profile, state), "training_notice": training["notice"],
        })
        if inputs.operator not in catalog()["operators"]:
            return {**payload, "message": "已收录干员培养档案；技能伤害规则尚未覆盖。"}
        if skill is None:
            return {**payload, "message": "当前精英阶段没有可用于计算的技能。"}
        selection = select_rank(profile, skill, elite, state=state, account=account, level=level,
                                account_reference=inputs.rank_reference == "account",
                                run_common_reference=inputs.rank_reference == "common")
        skill_profile = profile["skills"][skill - 1]
        maximum_rank = min(10 if elite == 2 else 7, len(skill_profile["levels"]))
        rank = min(inputs.rank or selection["rank"], maximum_rank)
        payload.update(rank=rank, rank_max=maximum_rank, rank_source=rank_label(selection),
                       rank_override=inputs.rank is not None,
                       account_rank=selection["account_rank"] if selection["account_usable"] else None,
                       common_rank=selection["common_reference"]["rank"] if selection["common_reference_usable"] else None)
        scenario = {
            "operator": inputs.operator, "skill": skill, "skill_rank": rank, "elite": elite, "level": level,
            "trust": fields.get("trust", 100), "potential": fields.get("potential", 1),
            "module_id": fields.get("module_id"), "module_level": fields.get("module_level", 0),
            "enemy_defense": inputs.defense, "enemy_resistance": inputs.resistance,
            "deployment_elapsed_seconds": inputs.elapsed, "continuous_attacks": inputs.continuous_attacks,
            "timing_mode": "frames",
            "relic_ids": [rid for rid in run.held_relic_ids() if rid in mechanics()["relics"]],
            "inventory_status": run.inventory_status(), "relic_history_context": run.relic_history_context(),
            "run_config": config if inputs.apply_run_settings else {},
        }
        metadata = run_operator_metadata(member)
        for key in ("recruitment_kind", "char_buff_ids", "char_buffs_complete", "char_buff_absent_ids", "char_buff_pending_ids"):
            if key in metadata:
                scenario[key] = metadata[key]
        resources = run.calculation_resources()
        context = {key: row["value"] for key, row in resources.items() if "value" in row}
        parts = resources.get("parts_count", {})
        if type(parts.get("capacity")) is int and type(parts.get("value")) is int:
            context["empty_slots"] = parts["capacity"] - parts["value"]
        scenario["relic_context"] = context
        scenario["relic_context_source"] = "本局最近确认的计数"
        unconfirmed = [label for key, label in _CULTIVATION_LABELS if key not in fields
                       and not (key == "level" and inputs.level is not None)]
        if state.get("scope") == "run":
            unconfirmed.extend(label + "（账号参考）" for key, label in _CULTIVATION_LABELS
                               if key in fields and key not in state["run_confirmed_fields"])
        elif fields:
            unconfirmed.append("本局实际培养（当前为干员详情档案）")
        if inputs.rank is not None or selection["manual_reference_applied"] or selection["common_reference_applied"]:
            unconfirmed.append("所选技能等级（局外模拟）")
        elif not selection["known"]:
            unconfirmed.append("所选技能等级")
        scenario["unconfirmed_training"] = unconfirmed
        if target:
            scenario["target_enemy"] = {**target, **({"orb_mode": inputs.orb_mode} if payload["source_orb"] else {})}
        if inputs.enemy and not target:
            return {**payload, "message": "先前的敌人引用已失效，请重新选择目标。"}
        difficulty = difficulty_value(config.get("difficulty"))
        archive_grade_missing = (inputs.apply_run_settings and difficulty is not None
                                 and str(difficulty) not in config_data()["difficulties"]
                                 and (not target or "current_reference" not in target))
        if archive_grade_missing:
            scenario["run_config"] = {key: value for key, value in config.items() if key != "difficulty"}
        if inputs.window_seconds is not None:
            scenario["window_seconds"] = inputs.window_seconds
        skill_row = skill_profile["levels"][rank - 1]
        healing = has_healing(inputs.operator, skill)
        options = scenario_options(profile, scenario, skill_row, inputs.options)
        healing_max = option_limit("healing_targets", 100, profile, scenario, skill_row) if healing else None
        scenario["healing_targets"] = min(inputs.healing_targets, healing_max) if healing else 1
        payload.update(options=options, healing_max=healing_max, healing_targets=scenario["healing_targets"])
        try:
            result = calculate_damage(scenario)
        except ValueError as error:
            return {**payload, "message": str(error)}
        apply_relic_history_notice(scenario, result)
        if archive_grade_missing:
            result["estimate"]["complete"] = False
            result["estimate"]["warnings"].append(
                f"本局已读保密等级 {difficulty}；当前目标不具备该难度的固定修正资料，本次按已知条件估算。")
        payload["result"] = present_damage_result(scenario, result)
        return payload

    @staticmethod
    def environment(config, use_run):
        squad, grade, zone = (config.get(key) or {} for key in ("squad", "difficulty", "zone"))
        return dict(mode="套用本局分队与难度" if use_run else "纯档案预览",
                    squad=squad.get("name"), grade=grade.get("value"), zone=zone.get("name"))

    @staticmethod
    def training_rows(profile, state):
        fields = state.get("fields", {})
        module = next((row["name"] for row in profile["modules"] if row["id"] == fields.get("module_id")), "未装备")
        values = {**fields, "module_id": module}
        return [dict(label=label, value=values[key] if key in fields else None,
                     source=("本局读取" if key in state.get("run_confirmed_fields", ()) else "账号档案参考")
                     if key in fields else "") for key, label in _CULTIVATION_LABELS]
