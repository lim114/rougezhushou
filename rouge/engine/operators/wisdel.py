from rouge.engine.combat import UnresolvedPhase


def attack(plan):
    main = plan.combat.talent("好礼", "attack@main_atk_scale", 1)
    probability = plan.combat.talent("好礼", "attack@prob", 0)
    shock_count = (
        2 if plan.combat.module_parts and plan.combat.s.get("module_id") == "uniequip_002_wisdel" else 1
    )
    scale = 1
    shock_scale = 0.5
    if not plan.normal and plan.combat.n == 1:
        plan.mode = "next_attack"
        plan.duration = plan.interval if plan.window is None else plan.window
        shock_count += 2
        shock_scale = plan.bb["append_atk_scale"]
    elif not plan.normal and plan.combat.n == 3:
        plan.mode = "ammo"
        scale = plan.bb["attack@atk_scale_3"]
        probability = plan.bb["attack@prob"]
        from rouge.data_ref.relic_events import ammunition_rounds

        plan.ammo_rounds = ammunition_rounds(
            int(plan.bb["attack@trigger_time"]),
            1,
            plan.combat.s,
            minimum_interval=plan.interval * plan.speed / 600,
        )
        plan.duration = plan.ammo_rounds * plan.interval
        if plan.window is not None:
            plan.duration = min(plan.duration, plan.window)
    if not plan.normal and plan.combat.n == 1:
        stream = plan.timeline.attacks(
            3600 if plan.window is None else plan.window,
            plan.interval,
            plan.speed,
            attribute_speed=plan.speed_reference,
            limit=1,
        )
        events = (
            stream.get("emitted_times_seconds", stream["times_seconds"])
            if plan.window is None
            else stream["times_seconds"]
        )
    else:
        events = plan.attack_times()
    count = len(events)
    overload = not plan.normal and plan.combat.n == 2 and plan.combat.s.get("overload", False)
    if overload:
        count *= 4
        scale = plan.bb["attack@atk_scale_ol"]
    plan.emit(
        "维什戴尔主攻击",
        plan.attack * scale * main,
        "physical",
        count,
        event_times=None if overload or plan.mode == "next_attack" else events,
    )
    if count and (overload or plan.mode == "next_attack"):
        plan.components[-1]["actual_total"] = None
    plan.emit("余震", plan.attack * scale * main * shock_scale, "physical", count * shock_count)
    if count:
        plan.components[-1]["actual_total"] = None
    # The described single-check chance does not prove independent
    # draws, shadow consumption order or an explosion count.
    plan.emit(
        "残影单次爆炸条件参考",
        plan.attack * plan.combat.talent("好礼", "attack@bomb_atk_scale"),
        "physical",
        0,
    )
    if count and probability:
        plan.components[-1]["actual_total"] = None
    ghosts = plan.combat.option("ghost_count", 0, maximum=3, integer=True)
    if ghosts:
        token, token_effects = plan.combat.token_reference("token_10035_wisdel_wward")
        # Explicit cast count avoids asserting a deterministic random SP regeneration schedule.
        cast_count = plan.combat.option("ghost_casts", 0, maximum=1000, integer=True)
        if cast_count and plan.window == 0:
            raise ValueError("零长度观察窗口不能声明魂灵施放命中。")
        token_attack = token["attack"] * (
            1 + sum(e["value"] for e in token_effects if e["kind"] == "attack_pct")
        )
        plan.emit("魂灵之影施放", token_attack, "magic", 0, effects=token_effects)
        if cast_count and plan.duration > 0 and plan.timeline.options.get("target_disappears_seconds") != 0:
            plan.components[-1]["actual_total"] = None
    plan.combat.notes.append(
        "好礼和余震只列条件参数参考；随机独立性、残影刷新/消耗顺序及次生事件时间未核验，不推算爆炸期望。魂灵之影有随机技力回复，使用指定施放次数，未推定自动频率。"
    )


def unresolved_phase(self):
    if self.n == 1:
        return UnresolvedPhase(
            "定点清算" + "实际技能绑定与结束/阻回未核验；不由普通攻击结束推导完整周期。",
            reset_initial=True,
            incomplete=False,
        )


def attach_secondary(self, result, view):
    if self.s["operator"] == "char_1035_wisdel":
        ghosts = self.option("ghost_count", 0, maximum=3, integer=True)
        ghost_casts = int(self.option("ghost_casts", 0, maximum=1000, integer=True)) if ghosts > 0 else 0
        result["wisdel_secondary_reference"] = {
            "described_single_check_probability": self.bb.get(
                "attack@prob", self.talent("好礼", "attack@prob", 0)
            )
            if self.n == 3
            else self.talent("好礼", "attack@prob", 0),
            "explosion_per_hit_reference": next(
                c["per_hit"] for c in view.full["components"] if c["name"] == "残影单次爆炸条件参考"
            ),
            "explosion_expected_count": None,
            "random_independence_verified": False,
            "shadow_lifecycle_verified": False,
            "secondary_hit_times_seconds": None,
            "source_possible": {
                "cast": any(c["hits"] for c in view.full["components"] if c["name"] == "维什戴尔主攻击"),
                "window": any(c["hits"] for c in view.shown["components"] if c["name"] == "维什戴尔主攻击"),
            },
            "s1_binding_verified": False,
            "ghost_casts_requested": ghost_casts,
            "ghost_per_cast_damage_reference": next(
                (c["per_hit"] for c in view.full["components"] if c["name"] == "魂灵之影施放"), None
            ),
            "ghost_cast_times_seconds": None,
            "ghost_full_cast_attribution_verified": False,
            "ghost_declared_count_damage_reference": ghost_casts
            * next((c["per_hit"] for c in view.full["components"] if c["name"] == "魂灵之影施放"), 0),
        }
        from rouge.engine.uncertain_sources import mask_pending_damage

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["complete_definition"] = "余震与残影只列条件参数；实际命中时钟、随机独立性和生命周期未核验。"
        if view.clock.phase:
            result["complete"] = False
            result["estimate"]["complete"] = False
        from rouge.data_ref.wisdel_summon_qualification import (
            reference as summon_qualification_reference,
        )

        result["wisdel_summon_qualification_reference"] = summon_qualification_reference(self.p, self.s)
