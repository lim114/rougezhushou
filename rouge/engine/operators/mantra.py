import math

from rouge.engine.timing import FPS


def attack(plan):
    def mantra_hit(scale, time, name):
        plan.emit(name, plan.attack * scale, "magic", 1, event_times=[time])
        component = plan.components[-1]
        component["damage_buildup"] = {
            "element": "neural",
            "ratio": plan.bb.get("ep_damage_ratio", plan.bb.get("attack@ep_damage_ratio", 0)),
        }
        if plan.combat.n == 2:
            component.update(event_chain=f"mantra_s2:{time}", event_order=0)
        plan.mantra_attacks.append(component)

    if plan.normal:
        plan.regular("magic")
    elif plan.combat.n == 1:
        plan.mode = "next_attack"
        plan.duration = plan.interval if plan.window is None else plan.window
        # Full skill means its one actual release, even if windup or
        # reacquisition takes longer than the nominal attack interval.
        horizon = 3600 - 1 / FPS if plan.window is None and plan.timeline.mode == "frames" else None
        for time in plan.attack_times(horizon):
            mantra_hit(plan.bb["atk_scale"], time, "共鸣溃缩")
    elif plan.combat.n == 2:
        for time in plan.attack_times():
            mantra_hit(plan.bb["attack@atk_scale"], time, "意识联协主目标")
        plan.combat.notes.append("意识联协的跳跃攻击其他敌人，不重复计入当前主目标。")
    else:
        plan.regular("magic")
        overflow = plan.combat.option("palsy_overflow_hits", 0, maximum=10000, integer=True)
        plan.emit("无言为真溢出跳跃", plan.attack * plan.bb["atk_scale"], "elemental", overflow)
    if not plan.normal:
        triggers = plan.combat.option("palsy_triggers", 0, maximum=10000, integer=True)
        plan.emit(
            "麻痹触发天赋",
            plan.attack * plan.combat.talent("噤声限域", "atk_scale"),
            "elemental",
            triggers if "噤声限域" in plan.combat.tv else 0.0,
        )
        manual = [c for c in plan.components if c["name"] in ("麻痹触发天赋", "无言为真溢出跳跃")]
        from rouge.engine.uncertain_sources import preserve_unplaced_sources

        reference = preserve_unplaced_sources(
            manual, window=plan.window, target_lifetime=plan.timeline.options.get("target_disappears_seconds")
        )
        rows = [("声明当前目标麻痹触发次数", triggers, "次")]
        if plan.combat.n == 3:
            rows += [
                ("声明当前目标溢出跳跃命中次数", overflow, "次"),
                ("溢出跳跃间隔原表参数", plan.bb["interval_projectile_trigger"], "秒"),
            ]
        plan.external_event_reference = {
            **reference,
            "kind": "mantra_events",
            "parameter_rows": rows,
            "notes": [
                "场上麻痹与溢出次数只保留当前培养/当前技能攻击力下的条件参考；实际发生时技能阶段和快照未知。",
                "不从层数、总技能时长或间隔参数生成时刻；不自动归属完整施放或周期，不推测10%不消耗层数的独立次数。",
            ],
        }
    if plan.timeline.options.get("target_disappears_seconds") == 0:
        for c in plan.components:
            c["hits"] = 0
            c["total"] = 0
            if "times_seconds" in c:
                c["times_seconds"] = []
        plan.mantra_attacks = []
        plan.timeline.streams = []
    # Skill 1 has no evidenced same-hit callback order. If the target
    # is already breaking, both damage sources exist before modifiers;
    # the ordinary simultaneous-source guard must remain in force.
    if not plan.normal and plan.combat.n == 1 and plan.combat.s.get("enemy_in_neural_break"):
        for component in plan.mantra_attacks:
            time = component["times_seconds"][0]
            if time < 10:
                plan.emit(
                    "爆发期间附带元素",
                    plan.attack * plan.bb["element_atk_scale"],
                    "elemental",
                    1,
                    event_times=[time],
                )
    plan.combat.notes.append(
        "真言附带神经损伤按实际法术伤害比例积累；麻痹触发/溢出跳跃使用指定次数，不把麻痹层数直接当伤害。"
    )


def after_modifiers(plan):
    # Damage-dependent buildup is derived only after sourced damage
    # modifiers settle. It is not an independent attack-ATK effect.
    plan.neural_events = []
    for component in plan.mantra_attacks:
        ratio = component["damage_buildup"]["ratio"]
        amounts = component.get("event_amounts", [component["per_hit"]] * component["hits"])
        plan.neural_events.extend(
            (time, amount * ratio) for time, amount in zip(component["times_seconds"], amounts, strict=True)
        )
    factor = math.prod(
        r["value"] for r in plan.combat.s.get("_relic_rules", []) if r["kind"] == "buildup_factor"
    )
    amounts = [amount * factor for _, amount in plan.neural_events]
    plan.emit(
        "潜在神经损伤积累（不是生命伤害）",
        0,
        "buildup",
        len(amounts),
        event_times=[time for time, _ in plan.neural_events],
    )
    plan.components[-1].update(
        event_amounts=amounts,
        total=sum(amounts),
        per_hit=sum(amounts) / len(amounts) if amounts else 0,
    )
    bursts = plan.combat.neural(plan.neural_events, plan.components)
    if plan.combat.n == 1 and not plan.normal and bursts:
        warning = "共鸣溃缩：同次命中刚触发神经爆发时，附带元素的判断顺序尚未核验；该次附带元素未计入。"
        if warning not in plan.combat.warnings:
            plan.combat.warnings.append(warning)
    if plan.combat.n == 2 and not plan.normal:
        breaks = ([0] if plan.combat.s.get("enemy_in_neural_break") else []) + bursts
        for component in plan.mantra_attacks:
            time = component["times_seconds"][0]
            if any(start <= time < start + 10 for start in breaks):
                # PRTS skill-2 note: arts -> neural buildup -> element.
                # This child occurs after its parent, so cannot consume
                # another first-hit bonus or create a fabricated tie.
                plan.emit(
                    "爆发期间附带元素",
                    plan.attack * plan.bb["attack@element_atk_scale"],
                    "elemental",
                    1,
                    event_times=[time],
                )
                plan.components[-1].update(event_chain=component["event_chain"], event_order=2)
