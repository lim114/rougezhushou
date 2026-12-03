import math

from rouge.core.formatting import metric, section
from rouge.data_ref.catalog import catalog


def add_environment(result, sections):
    enemy = result.get("relic_resolution", {}).get("enemy_effects", {})
    if enemy.get("hp_factors"):
        sections.append(
            section(
                "relic_enemy",
                "藏品敌方生命修正",
                [metric("hp_factor", "目标生命缩放系数", math.prod(enemy["hp_factors"]))],
                ["供关卡敌人生命估计使用；当前单目标供靶计算没有按血量死亡截断，不能据此宣称击杀时间。"],
            )
        )
    if enemy.get("hp_composition_pending"):
        sections.append(
            section(
                "relic_enemy_unresolved",
                "居民生命组合待核验",
                [metric("hp_factor", "厄运火杆与其他生命藏品的复合倍率", None)],
                ["当前敌方生命参考保留已接入来源，未额外乘0.6；不由文字减益擅自推断叠乘或加算。"],
            )
        )
    resolution = result.get("relic_resolution", {})
    if resolution.get("records"):
        labels = {
            "applied": "已计算支持部分",
            "bound": "已确认绑定当前干员；效果见个人强化条目",
            "incomplete": "条件缺失或机制未覆盖",
            "inapplicable": "当前干员不适用",
            "non_output": "无干员输出加成",
            "reference_only": "战斗相关效果仅作资料",
        }
        evidence = section(
            "relic_evidence",
            "藏品核验",
            notes=[
                r["name"]
                + "："
                + labels[r["status"]]
                + (
                    "；领取干员：" + catalog()["operators"][r["recipient"]]["name"]
                    if r.get("recipient")
                    else ""
                )
                + ("；缺 " + "、".join(r["missing_conditions"]) if r["missing_conditions"] else "")
                for r in resolution["records"]
            ],
        )
        sections.append(evidence)
        references = [
            r for r in resolution["records"] if r.get("reference_effects") or r.get("reference_pending")
        ]
        if references:
            sections.append(
                section(
                    "relic_combat_reference",
                    "藏品效果资料",
                    notes=[r["name"] + "：" + r.get("reference_usage", "") for r in references]
                    + [
                        "涉及击倒、受击、实时生命/屏障或站位的部分只保留资料，不计入局外数值，也不要求战斗事件输入。",
                        "同件藏品的稳定加成如适用仍单独计算；资料中的战斗收益未包含在所显示的输出中。",
                    ],
                )
            )
        used = {
            e[k]
            for r in resolution["records"]
            for e in r["applied"]
            for k in ("condition", "recipient_condition")
            if e.get(k) in resolution.get("context", {})
        }
        labels = {
            "gold": "源石锭",
            "parts_count": "零件数",
            "current_hp_ratio": "当前生命比例",
            "adjacent_allies": "相邻我方单位",
            "deployed_casters": "实际在场术师",
            "skill_cast_stacks": "已确认技能叠层",
            "altar_stacks": "圆石祭坛实际层数",
            "chitin_recipient": "当前干员刺刃受益标记",
            "battle_start_shields": "开战时对局护盾值",
            "blocked_enemies": "本体情景阻挡敌人数",
            "probe_stacks": "探测先锋实际层数",
        }
        labels.update(
            empty_slots="零件箱空栏数",
            grudge_stacks="仇名录实际击杀叠层",
            deployed_seconds="在场秒数",
            near_protection_point="目标点周围八格标记",
            enemy_first_damage_unused="对该目标首伤未触发标记",
            entered_zone_count="累计进入新区域数",
            active_other_aura_sources="犬植浆生效的其他光环数",
            mercenary_recipient="佣兵饰物实际受益标记",
            mercenary_stacks="佣兵饰物总层数（含初始层）",
            fire_rod_stacks="厄运火杆实际层数",
            deployment_hp_ratio="本次部署事件前生命比例",
            deployment_loss_unused="本次部署损血尚未触发标记",
        )
        if used:
            evidence["notes"].append(
                "条件参考："
                + "、".join(labels.get(k, k) + "=" + str(resolution["context"][k]) for k in sorted(used))
                + "；"
                + resolution["context_source"]
                + "。"
            )
        for record in resolution["records"]:
            caps = {
                e["condition"]: e["maximum"]
                for e in record["applied"]
                if e.get("condition") and "maximum" in e
            }
            for key, cap in caps.items():
                if resolution.get("context", {}).get(key, 0) > cap:
                    evidence["notes"].append(
                        record["name"]
                        + "：提供的"
                        + labels.get(key, key)
                        + "超过计数上限，按"
                        + str(int(cap))
                        + "计入加成。"
                    )
    environment = result.get("run_resolution", {})
    enemy = environment.get("enemy")
    if enemy:
        names = {"maxHp": "预计生命值", "atk": "预计攻击力", "def": "预计防御", "magicResistance": "预计法抗"}
        spawn = enemy.get("spawn_hp")
        if spawn:
            names["maxHp"] = "已接入生命来源参考（未含随机出生加成）"
        rows = [metric(key, label, enemy["stats"][key]) for key, label in names.items()]
        weight_changed = any("massLevel" in step.get("deltas", {}) for step in enemy["steps"])
        if weight_changed:
            names["massLevel"] = "预计重量"
            rows.append(metric("massLevel", names["massLevel"], enemy["stats"]["massLevel"], "重量等级"))
        rows.append(metric("damage_factor", "难度承伤独立倍率", enemy["damage_factor"]))
        for dtype, factor in enemy.get("type_factors", {}).items():
            rows.append(
                metric(
                    "intrinsic_" + dtype, ("物理" if dtype == "physical" else "法术") + "自身承伤倍率", factor
                )
            )
        notes = [
            enemy["stage_name"]
            + " · "
            + enemy["stage_difficulty"]
            + " · "
            + enemy["name"]
            + " · "
            + (enemy["level_type"] or "类别未确认")
        ]
        for step in enemy["steps"]:
            values = "、".join(names.get(k, k) + "×" + f"{v:.6g}" for k, v in step.get("factors", {}).items())
            values = values or "、".join(
                names.get(k, k) + f"{v:+.6g}" for k, v in step.get("deltas", {}).items()
            )
            values = values or "、".join(
                ("物理" if k == "physical" else "法术") + "承伤×" + str(v)
                for k, v in step.get("type_factors", {}).items()
            )
            notes.append(step["label"] + "：" + (values or "承伤×" + str(step["damage_factor"])))
            if step.get("evidence"):
                notes.append(step["evidence"]["source_note"] + " 来源：" + step["evidence"]["source_url"])
        notes += enemy["pending"] + ["敌人技能、阶段与动态环境尚未模拟；候选不代表必定出场。"]
        if weight_changed:
            notes.append("重量允许为负；此处不据此计算位移距离、控制时长或额外伤害。")
        sections.append(section("enemy_environment", "关卡目标与环境修正", rows, notes))
        if spawn:
            rows = [
                metric("untriggered_max_hp", "未触发的生命参考", spawn["untriggered_max_hp"]),
                metric("triggered_max_hp", "触发的生命参考", spawn["triggered_max_hp"]),
                metric("probability", "单个敌人出生触发概率", spawn["probabilities"]["triggered"] * 100, "%"),
            ]
            notes = [
                "未观测当前出生分支；两种生命值是局外预览，不将概率加权生命当作实际数值。",
                "3%为单个敌人的来源概率，不推定各敌人之间独立，也不据此推算整关至少一次触发概率。",
                "生命分支不改变防御/法抗或持续供靶伤害与回转；不推算实际死亡和击杀时间。",
            ]
            if spawn.get("verified_final_hp_sources"):
                notes.append(
                    "已核对的最终生命倍率："
                    + "、".join(
                        catalog()["relics"][rid]["name"] for rid in spawn["verified_final_hp_sources"]
                    )
                    + "；按已确认计数计算，并在咖啡直接乘算层之后相乘。计数获取、重置与敌人动态阶段仍未自动核验。"
                )
            if spawn["excluded_hp_sources"]:
                rows.append(
                    metric(
                        "single_item_triggered_max_hp",
                        "单件猎犬咖啡强化生命参考（隔离其他生命藏品）",
                        spawn["single_item_triggered_max_hp"],
                    )
                )
                notes.append(
                    "随机出生生命与其他生命藏品的组合尚未核验："
                    + "、".join(catalog()["relics"][rid]["name"] for rid in spawn["excluded_hp_sources"])
                    + "；复合触发生命值保持未知。"
                )
            sections.append(section("enemy_spawn_hp", "猎犬咖啡出生生命分支", rows, notes))
    if environment.get("squad") or environment.get("difficulty"):
        notes = list(environment.get("notes", [])) + list(environment.get("pending", []))
        difficulty = environment.get("difficulty")
        if difficulty:
            source = difficulty.get("source", "明确提供的计算情景")
            if not isinstance(source, str):
                source = "未确认（来源字段不是文本）"
            notes.insert(0, "本局保密等级：" + str(difficulty["value"]) + "；来源：" + source)
        labels = {"attack_pct": "分队攻击加成", "hp_pct": "分队生命加成", "defense_pct": "分队防御加成"}
        rows = [
            metric(r["kind"], labels[r["kind"]], r["value"] * 100, "%")
            for r in environment.get("applied", [])
            if r["kind"] in labels
        ]
        sections.append(section("run_environment", "本局配置与修正", rows, notes))
    return environment


def add_team_references(environment, sections, result):
    squad_reference = environment.get("squad_unlock_reference")
    if squad_reference:
        notes = ["档案解锁条件：" + squad_reference["unlock_condition_reference"]]
        technology = squad_reference["technology_node_reference"]
        if technology:
            notes.append("对应科技资料：" + technology["name"])
            gate = technology["gate_reference"]
            if gate:
                notes.append("科技生效门槛资料：" + gate["enable_description_reference"])
        notes.append(
            "这里只列条件资料；账户解锁与条件实际激活未知，不据此切换分队版本或追加效果。当前明确确认的本局效果按原情景计算。"
        )
        sections.append(
            section(
                "squad_unlock_reference",
                "强化分队 · 条件资料",
                [
                    metric("account_unlock", "账户解锁状态", None),
                    metric("activation", "解锁条件实际激活", None),
                ],
                notes,
            )
        )
    susuro = result.get("susuro_module_healing_reference")
    if susuro:
        qualified = susuro["qualified"]
        sections.append(
            section(
                "susuro_module_healing",
                "苏苏洛模组 · 受疗者生命条件",
                [
                    metric("recipient_ratio", "声明受疗者生命比例", susuro["recipient_hp_ratio"], ""),
                    metric(
                        "qualified",
                        "基包条件判断",
                        "未知" if qualified is None else "符合" if qualified else "不符合",
                    ),
                    metric("healing_factor", "直接治疗情景倍率", susuro["factor"], "倍"),
                    metric("regen_factor", "自然生命回复额外倍率", 1, "倍"),
                    metric("actual_hp_trajectory", "实际受疗者血量变化", "未知"),
                    metric("native_tolerance", "原生比较容差", susuro["epsilon_ratio_reference"], "生命比例"),
                ],
                [
                    "此输入属于受疗者，与苏苏洛自身生命、缺失生命及敌人血量无关；未指定时不默认满血或低血。",
                    "基包LE按Q32.32原值与阈值加42950原始单位比较：恰好50%符合，容差内稍高于50%也可能符合；当前热更新未核验。",
                    "15%为治疗输出层增强，与低费受疗及三花受疗因子分别作用；不增强自然生命回复。固定比例情景不证明实际友方获取、覆盖、血量轨迹或治疗时刻。",
                ],
            )
        )
    guardian = result.get("guardian_module_healing_reference")
    if guardian:
        qualified = guardian["qualified"]
        boundary = (
            "比例原值 < 阈值原值 −42950" if guardian["comparison"] == "LT" else "比例原值 < 阈值原值 +42950"
        )
        sections.append(
            section(
                "guardian_module_healing",
                guardian["operator_name"] + "模组 · 受疗者生命条件",
                [
                    metric("recipient_ratio", "声明受疗者生命比例", guardian["recipient_hp_ratio"], ""),
                    metric("comparison", "当前基包条件门", guardian["comparison"]),
                    metric(
                        "qualified",
                        "固定比例条件判断",
                        "未知" if qualified is None else "符合" if qualified else "不符合",
                    ),
                    metric("healing_factor", "直接治疗情景倍率", guardian["factor"], "倍"),
                    metric("regen_factor", "生命回复额外倍率", 1, "倍"),
                    metric("actual_hp_trajectory", "实际受疗者血量变化", "未知"),
                ],
                [
                    boundary + "；古米LT与黍LE来自各自当前resKey和buff模板，不按相同文字统一比较。",
                    "受疗者比例独立于自身生命、敌人血量和缺失生命；未指定不默认满血或低血。",
                    "固定比例只改变已建模直接治疗分项，与已核验受疗因子独立作用。自然生命回复、播种地块回复、物理攻击和技力时钟不乘此倍率。",
                    "固定比例不证明实际生命变化、友方获取/资格、范围或技能结束和充能时钟；当前热更新未核验。",
                ],
            )
        )
