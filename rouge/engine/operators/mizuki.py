from rouge.engine.combat import UnresolvedPhase


def attack(plan):
    if not plan.normal and plan.combat.n == 1:
        plan.mode = "next_attack"
        plan.duration = plan.interval if plan.window is None else plan.window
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
        plan.emit("唤醒物理", plan.attack * plan.bb["atk_scale"], "physical", 1 if events else 0)
        if events:
            plan.components[-1]["actual_total"] = None
        plan.emit(
            "唤醒额外法术",
            plan.attack
            * plan.combat.talent("创伤性癔症", "attack@mizuki_t_1.atk_scale")
            * plan.bb["talent_scale"],
            "magic",
            1 if events else 0,
        )
        if events:
            plan.components[-1]["actual_total"] = None
    else:
        plan.regular()
        plan.regular(
            "magic", plan.combat.talent("创伤性癔症", "attack@mizuki_t_1.atk_scale"), name="创伤性癔症"
        )
    if plan.combat.mizuki_amb_y_reference:
        for component in plan.components:
            if component["name"] in ("唤醒额外法术", "创伤性癔症"):
                component.pop("times_seconds", None)
                component["timing_reference"] = (
                    "original first-talent conditional reference; module attachment unverified"
                )
                if component["hits"]:
                    component["actual_total"] = None
    plan.combat.notes.append("单目标为天赋可选目标；多人时天赋优先最低生命值，不将全场人数乘入当前敌人伤害。")


def apply_talents(self):
    if self.s.get("enemy_below_half"):
        self.atk_bonus += self.talent("反移情", "atk")


def unresolved_phase(self):
    if self.n == 1:
        return UnresolvedPhase(
            "唤醒" + "实际技能绑定与结束/阻回未核验；不由普通攻击结束推导完整周期。",
            reset_initial=True,
            incomplete=False,
        )


def attach_wake(self, result, view):
    if view.clock.phase:
        result["mizuki_s1_reference"] = {
            "physical_per_hit_reference": next(
                c["per_hit"] for c in view.full["components"] if c["name"] == "唤醒物理"
            ),
            "arts_per_hit_reference": next(
                c["per_hit"] for c in view.full["components"] if c["name"] == "唤醒额外法术"
            ),
            "source_possible": {
                "cast": any(c["hits"] for c in view.full["components"]),
                "window": any(c["hits"] for c in view.shown["components"]),
            },
            "source_acquisition_times": {
                "cast": [t for stream in view.full["timing"]["streams"] for t in stream["times_seconds"]],
                "window": [t for stream in view.shown["timing"]["streams"] for t in stream["times_seconds"]],
            },
            "skill_binding_verified": False,
            "actual_cast_end_seconds": None,
        }
        from rouge.engine.uncertain_sources import mask_pending_damage

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["complete"] = False
        result["estimate"]["complete"] = False


def attach_module(self, result, view):
    if self.mizuki_amb_y_reference:
        talent = self.mizuki_amb_y_reference
        arts = next(c for c in view.full["components"] if c["name"] in ("唤醒额外法术", "创伤性癔症"))
        result["mizuki_amb_y_reference"] = {
            "original_first_talent": {
                "name": talent["name"],
                **talent["reference_identity"],
                "blackboard": dict(talent["values"]),
                "reference_only": True,
                "per_hit_damage_reference": arts["per_hit"],
                "attachment_verified": False,
            },
            "hidden_module_ability": talent["unresolved_module_ability"],
            "actual_extra_healing": None,
            "kill_recovery_clock_verified": False,
            "source_possible": {
                "cast": bool(arts["hits"]),
                "window": any(
                    c["hits"] for c in view.shown["components"] if c["name"] in ("唤醒额外法术", "创伤性癔症")
                ),
            },
        }
        from rouge.engine.uncertain_sources import mask_pending_damage

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        # No kill-count/kill-clock input or native recovery callback exists.
        # Keep the old modeled healing subtotal, not an actual zero total.
        # A missing current target does not exclude kills elsewhere.
        recovery_possible = lambda plan: bool(plan and plan["duration"] > 0)
        cast_recovery = recovery_possible(view.full)
        window_recovery = recovery_possible(view.shown)
        cycle_recovery = view.output.cycle is not None and (
            cast_recovery or recovery_possible(view.output.normal)
        )
        skill = result["estimate"]["skill"]
        result["known_healing_subtotals"] = {
            key: skill[key]
            for key in (
                "total_healing",
                "phase_healing",
                "window_healing",
                "cycle_healing",
                "cycle_hps",
                "window_hps",
            )
        }
        result["mizuki_amb_y_reference"]["recovery_source_possible"] = {
            "cast": cast_recovery,
            "window": window_recovery,
            "cycle": bool(cycle_recovery),
        }
        if cast_recovery:
            skill["total_healing"] = skill["phase_healing"] = None
        if window_recovery:
            result["total_healing"] = None
            skill["window_healing"] = skill["window_hps"] = None
        if cycle_recovery:
            skill["cycle_healing"] = skill["cycle_hps"] = None
        result["complete"] = False
        result["estimate"]["complete"] = False
        result["estimate"]["notes"].append(
            "AMB-Y原版第一天赋参数仅保留条件参考；隐藏能力与原天赋的实际附着关系未核验，额外回复不生成治疗事件。"
        )
