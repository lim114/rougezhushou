def attack(plan):
    if plan.op == "char_1037_amiya3":
        # The reviewed INC-X data-only bundle replaces this same trait ratio.
        healing_scale = next(
            b["value"] for b in plan.combat.p["trait"]["candidates"][0]["blackboard"] if b["key"] == "scale"
        )
        if plan.combat.s.get("module_id") == "uniequip_002_amiya3":
            for part in plan.combat.module_parts:
                if (
                    part.get("target") == "TRAIT_DATA_ONLY"
                    and not part.get("isToken")
                    and part.get("validInGameTag") is None
                    and part.get("validInMapTag") is None
                ):
                    candidate = part["overrideTraitDataBundle"]["candidates"][0]
                    healing_scale = next(b["value"] for b in candidate["blackboard"] if b["key"] == "scale")
    if plan.op == "char_1001_amiya2" and not plan.normal:
        plan.attack += (
            plan.combat.base * plan.combat.talent("青色怒火", "atk") * (plan.bb.get("talent_scale", 2) - 1)
        )
    if plan.normal:
        plan.regular("magic")
        if plan.op == "char_1037_amiya3":
            plan.damage_healing("咒愈师伤害转治疗", healing_scale * min(1, plan.healing_targets))
    elif plan.op == "char_002_amiya":
        plan.regular(
            "true" if plan.combat.n == 3 else "magic",
            plan.bb.get("attack@atk_scale", 1),
            plan.bb.get("attack@times", 1),
        )
        if plan.combat.n == 2:
            plan.combat.notes.append("精神爆发结束后10秒晕眩；仅单一目标情景中八发均命中该目标。")
        if plan.combat.n == 3:
            plan.mode = "once_deploy"
    elif plan.op == "char_1001_amiya2":
        if plan.combat.n == 1:
            plan.regular("magic", times=2)
        else:
            kills = plan.combat.option(
                "amiya_slash_kills", 0, maximum=plan.bb["amiya2_s_2[kill].max_stack_cnt"], integer=True
            )
            # Immediate target search does not establish ten t=0 hits.
            plan.emit("绝影前九击", plan.attack * plan.bb["atk_scale"], "magic", plan.bb["times"] - 1)
            plan.emit("绝影终击", plan.attack * plan.bb["atk_scale_2"], "true", 1)
            plan.attack += plan.combat.base * plan.bb["amiya2_s_2[kill].atk"] * kills
            plan.regular("true", seconds=plan.combat.skill["duration"], name="绝影持续真伤")
            strengthened = plan.components[-1]
            plan.amiya_phase_reference = {
                "kind": "tactical_slashes",
                "nominal_skill_duration_parameter_seconds": plan.combat.skill["duration"],
                "declared_slash_kills": kills,
                "kill_attack_bonus_parameter": plan.bb["amiya2_s_2[kill].atk"],
                "kill_stack_cap_parameter": plan.bb["amiya2_s_2[kill].max_stack_cnt"],
                "strengthened_attack_reference": plan.attack,
                "isolated_attack_phase_reference": {
                    "phase_seconds": plan.combat.skill["duration"],
                    "timing": plan.timeline.output(),
                    "conditional_damage": strengthened["total"],
                    "conditional_hits": strengthened["hits"],
                    "per_hit_damage_reference": strengthened["per_hit"],
                },
                "actual_slash_end_seconds": None,
                "actual_strengthening_start_seconds": None,
                "actual_skill_end_seconds": None,
                "phase_clock_verified": False,
            }
            plan.unbound_cast_reference = {
                "kind": "amiya_slashes",
                "parameter_rows": [
                    ("斩击次数参数", plan.bb["times"], "次"),
                    ("前九击法术倍率参数", plan.bb["atk_scale"], "倍"),
                    ("最后一击真实倍率参数", plan.bb["atk_scale_2"], "倍"),
                    ("原表技能持续参数", plan.combat.skill["duration"], "秒"),
                    ("声明斩击击倒数量", kills, "个"),
                    ("每层击倒攻击加成参数", plan.bb["amiya2_s_2[kill].atk"] * 100, "%"),
                ],
                "notes": [
                    "立即寻找目标不证明10次斩击均在开启时命中；实际斩击结束、强化起点和完整结束未知。",
                    "声明击倒只沿用后续攻击力条件参考；击倒的先后未知，不倒推重写斩击。",
                ],
            }
            plan.timeline.streams = []
            if plan.window is not None:
                plan.duration = plan.window
            plan.mode = "once"
            plan.combat.notes.append(
                "绝影整场仅一次；35秒仅为原表技能持续参数，既有孤立攻击参考不证明斩击结束后另有35秒。"
            )
    else:
        if plan.combat.n == 1:
            plan.regular("magic")
            plan.damage_healing("咒愈师伤害转治疗", healing_scale * min(1, plan.healing_targets))
            # The skill grants this extra heal on each attack; it is
            # not an independently acquired friendly treatment.
            plan.regular(
                "healing",
                plan.bb["heal_scale"],
                plan.healing_targets,
                name="哀恸共情范围治疗",
                target_scope="enemy",
            )
        else:
            declared_hits = plan.combat.option("amiya_hit_targets", 1, maximum=100, integer=True)
            if declared_hits < 1:
                raise ValueError("amiya_hit_targets需要1到100之间的整数。")
            plan.attack = plan.combat.base_attack
            plan.instant("magic", plan.bb["atk_scale"], name="慈悲愿景开启伤害")
            plan.attack += plan.combat.base * plan.bb["atk"] * min(plan.bb["max_stack_cnt"], declared_hits)
            plan.regular("true", seconds=plan.combat.skill["duration"])
            strengthened = plan.components[-1]
            plan.unbound_source_components = [strengthened]
            plan.damage_healing("咒愈师伤害转治疗", healing_scale * min(1, plan.healing_targets))
            plan.amiya_phase_reference = {
                "kind": "medical_opening",
                "nominal_skill_duration_parameter_seconds": plan.combat.skill["duration"],
                "opening_attack_scale_parameter": plan.bb["atk_scale"],
                "opening_damage_reference": plan.components[0]["total"],
                "opening_healing_reference": plan.components[0]["total"]
                * healing_scale
                * min(1, plan.healing_targets),
                "declared_opening_hit_targets": declared_hits,
                "hit_attack_bonus_parameter": plan.bb["atk"],
                "hit_stack_cap_parameter": plan.bb["max_stack_cnt"],
                "strengthened_attack_reference": plan.attack,
                "isolated_attack_phase_reference": {
                    "phase_seconds": plan.combat.skill["duration"],
                    "timing": plan.timeline.output(),
                    "conditional_damage": strengthened["total"],
                    "conditional_hits": strengthened["hits"],
                    "per_hit_damage_reference": strengthened["per_hit"],
                },
                "actual_strengthening_start_seconds": None,
                "actual_skill_end_seconds": None,
                "opening_buff_healing_order_verified": False,
                "phase_clock_verified": False,
            }
            plan.unbound_cast_reference = {
                "kind": "amiya_medical_followup",
                "parameter_rows": [
                    ("开启单次攻击倍率参数", plan.bb["atk_scale"], "倍"),
                    ("原表技能持续参数", plan.combat.skill["duration"], "秒"),
                    ("声明开启命中敌人数", plan.amiya_phase_reference["declared_opening_hit_targets"], "个"),
                    ("每层命中攻击加成参数", plan.bb["atk"] * 100, "%"),
                ],
                "notes": [
                    "原描述立刻范围攻击保留既有单次参数来源，显式零观察窗口不产生开启伤害或其派生治疗。",
                    "开启伤害、命中加攻及派生治疗的实际链顺序未知；后续攻击只保留孤立条件参考。",
                ],
            }
            plan.timeline.streams = []
            plan.mode = "once"
        # Own regeneration is independent of the hostile target.
        regeneration_seconds = plan.duration if "诚挚期许" in plan.combat.tv else 0.0
        plan.emit(
            "诚挚期许本体生命回复",
            plan.combat.stats["hp"] * plan.combat.talent("诚挚期许", "hp_recovery_per_sec_by_max_hp_ratio"),
            "regeneration",
            regeneration_seconds,
        )
        if plan.combat.n == 2:
            plan.components[-1]["nominal_duration_reference_seconds"] = plan.duration
            if plan.duration > 0:
                plan.components[-1]["actual_total"] = None
            if plan.window is not None:
                plan.duration = plan.window
            plan.combat.notes.append(
                "32秒仅为原表技能持续参数；本体生命回复分项沿用名义时长参考，不受敌人零生命周期取消，实际总回复随结束时钟保持未知。"
            )
        plan.combat.notes.append(
            "阿米娅医疗：直接治疗与最大生命百分比生命回复分项；未凭空补齐其他友方最大生命。"
        )


def apply_talents(self):
    self.hp_bonus += self.talent("诚挚期许", "max_hp")
