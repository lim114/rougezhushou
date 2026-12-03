def attack(plan):
    if plan.normal:
        plan.regular("magic")
    else:
        if plan.combat.n == 2:
            repeat = plan.combat.s.get("haruka_repeat", False)
            plan.attack = (
                plan.combat.base * (1 + plan.combat.atk_bonus + (plan.bb["atk"] if repeat else 0))
                + plan.combat.atk_flat
            )
            if repeat:
                plan.mode = "infinite"
                plan.duration = plan.window if plan.window is not None else 30
        from rouge.data_ref.haruka_healing_reference import reference

        plan.haruka_healing_reference = reference(plan.combat.p, plan.combat.s, plan.combat.skill)
        scale = plan.haruka_healing_reference["healing_scale_parameter"]
        targets = min(plan.haruka_healing_reference["modeled_target_limit_reference"], plan.healing_targets)
        declared = min(
            plan.haruka_healing_reference["conditional_target_limit_reference"], plan.healing_targets
        )
        extra_targets = max(0, declared - targets)
        plan.regular("healing", scale, targets, name="护佑者普通治疗")
        body = plan.components[-1]
        if plan.haruka_healing_reference.get("selected_static_reference"):
            body["actual_total"] = None
            body["timing_reference"] = (
                "existing offline body attack preview; actual recipient heal callbacks unknown"
            )
        if extra_targets:
            plan.emit(
                "护佑者额外目标治疗（组合待核验）",
                plan.attack * scale,
                "healing",
                len(body["times_seconds"]) // int(targets) * extra_targets,
            )
        bursts = plan.combat.option("bubble_bursts", 0, maximum=10000, integer=True)
        flower_bursts = bursts if "扶摇花火" in plan.combat.tv else 0.0
        plan.emit(
            "扶摇花火", plan.attack * plan.combat.talent("扶摇花火", "heal_scale"), "healing", flower_bursts
        )
        if plan.combat.n == 2:
            plan.regular("magic", scale * plan.bb["atk_scale_extra"], targets, name="治疗衍生伤害")
            if plan.haruka_healing_reference.get("selected_static_reference"):
                plan.components[-1]["actual_total"] = None
                plan.components[-1]["timing_reference"] = (
                    "per-recipient adjacent enemy condition; actual heal/adjacency callbacks unknown"
                )
            if extra_targets:
                count = plan.components[-1]["hits"] / targets * extra_targets
                plan.emit(
                    "额外目标治疗衍生伤害（组合待核验）",
                    plan.attack * scale * plan.bb["atk_scale_extra"],
                    "magic",
                    count,
                )
            plan.emit(
                "浮泡治疗衍生伤害",
                plan.attack * plan.combat.talent("扶摇花火", "heal_scale") * plan.bb["atk_scale_extra"],
                "magic",
                flower_bursts,
            )
        triggers = 0
        if plan.combat.n == 3:
            triggers = plan.combat.option("levitate_triggers", 0, maximum=1000, integer=True)
            plan.emit("浮泡浮空持续伤害", plan.attack * plan.bb["atk_scale"], "magic", 0)
        manual = [
            c
            for c in plan.components
            if c["name"]
            in (
                "扶摇花火",
                "浮泡治疗衍生伤害",
                "浮泡浮空持续伤害",
                "护佑者额外目标治疗（组合待核验）",
                "额外目标治疗衍生伤害（组合待核验）",
            )
        ]
        from rouge.engine.uncertain_sources import preserve_unplaced_sources

        references = []
        for c in manual:
            alive = (
                None
                if c["damage_type"] == "healing"
                else plan.timeline.options.get("target_disappears_seconds")
            )
            r = preserve_unplaced_sources([c], window=plan.window, target_lifetime=alive)
            references.extend(r["conditional_components"])
            if c["name"] in ("护佑者额外目标治疗（组合待核验）", "额外目标治疗衍生伤害（组合待核验）"):
                # The existing body clock only supplies a relative
                # amount reference; it cannot prove acquisition for an
                # unverified extra recipient, including blocked owners.
                if plan.window != 0 and plan.duration > 0 and alive != 0:
                    c["actual_total"] = None
            if c["name"] == "浮泡浮空持续伤害":
                references[-1]["hits"] = references[-1]["total"] = None
                if triggers > 0 and r["source_possible"]:
                    c["actual_total"] = None
        if plan.timeline.options.get("target_disappears_seconds") == 0:
            for c in plan.components:
                if c["damage_type"] not in ("healing", "regeneration", "buildup"):
                    c["hits"] = 0
                    c["total"] = 0
                    if "times_seconds" in c:
                        c["times_seconds"] = []
        rows = [("声明窗口内浮泡破碎次数", bursts, "次")]
        plan.haruka_healing_reference.update(
            declared_healing_targets=plan.healing_targets,
            modeled_healing_targets=targets,
            conditional_healing_targets=declared,
            additional_conditional_targets=extra_targets,
            body_healing_reference_before_recipient_factor={
                key: body[key] for key in ("per_hit", "hits", "total")
            },
        )
        if plan.combat.n == 3:
            dot = next(c for c in manual if c["name"] == "浮泡浮空持续伤害")
            rows += [
                ("声明浮空触发次数", triggers, "次"),
                ("浮空持续参数", plan.bb["levitate_duration"], "秒"),
                ("浮空每跳伤害条件参考", dot["per_hit"], "伤害"),
                ("跳伤间隔参数", plan.bb["interval"], "秒"),
            ]
        plan.external_event_reference = {
            "kind": "haruka_bubbles",
            "conditional_components": references,
            "parameter_rows": rows,
            "notes": [
                "破裂次数只声明观察窗口内条件来源，未定位破裂/受疗及派生伤害时刻；不自动归完整施放、阶段或周期。",
                "敌方0秒生命周期不取消独立友方受疗；派生伤害需当前敌人邻接覆盖。浮空持续参数不证明首跳、刷新或实际跳数。",
            ],
        }
        if bursts > 0 and "扶摇花火" not in plan.combat.tv:
            plan.external_event_reference["notes"].append(
                "当前培养尚未解锁扶摇花火；浮泡破碎声明保留，但不产生该天赋治疗或二技能中依赖该治疗的派生伤害。"
            )
        plan.combat.notes.append(
            "遥的治疗衍生伤害保留邻近目标的条件参考；浮泡破碎/浮空计数不生成实际时钟或每次固定四跳。"
        )
