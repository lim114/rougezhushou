from rouge.engine.combat import UnresolvedPhase


def attack(plan):
    if not plan.normal:
        plan.attack += plan.combat.base * plan.combat.talent("天穹间的舞步", "atk")
        if plan.combat.n == 1:
            plan.mode = "deployment"
        if plan.combat.n == 3:
            plan.mode = "ammo"
            plan.ammo_rounds = int(plan.bb["attack@trigger_time"])
            plan.duration = plan.ammo_rounds * plan.interval
            if plan.window is not None:
                plan.duration = min(plan.duration, plan.window)
        if plan.combat.n == 2:
            nominal_horizon = plan.duration
            plan.duration = max(0, plan.duration - plan.bb["chant_duration"])
    plan.regular(
        "magic" if not plan.normal and plan.combat.n == 2 else "physical", plan.bb.get("attack@atk_scale", 1)
    )
    weight = plan.combat.option("enemy_weight", 3, maximum=100, integer=True)
    # Base declarations stay validated; prepared signed deltas also feed the talent.
    weight += plan.combat.s.get("_relic_enemy_effects", {}).get("weight_delta", 0)
    extra = plan.combat.talent(
        "飘浮大地之上",
        "atk_scale_hi" if weight <= plan.combat.talent("飘浮大地之上", "mass_level", 3) else "atk_scale_lo",
    )
    plan.regular("magic", extra, times=1 if "飘浮大地之上" in plan.combat.tv else 0, name="飘浮大地之上")
    if not plan.normal and plan.combat.n == 2:
        # Keep the existing isolated attack-phase parameter reference;
        # its origin is not a proved absolute takeoff clock.
        plan.aglna_attack_phase_reference = {
            "timing": plan.timeline.output(),
            "conditional_damage": sum(c["total"] for c in plan.components),
            "attack_phase_seconds": plan.duration,
        }
        for c in plan.components:
            c.pop("times_seconds", None)
            c["timing_reference"] = "isolated attack phase; absolute takeoff binding unverified"
            if (
                nominal_horizon > 0
                and plan.timeline.options.get("target_disappears_seconds") != 0
                and plan.timeline.options.get("target_windows") != []
            ):
                c["actual_total"] = None
        plan.timeline.streams = []
        plan.duration = nominal_horizon
    plan.combat.notes.append(
        "予愿安洁莉娜技能按起飞状态计算；二技能滑翔吟唱阶段不计普通攻击，重量决定额外法术倍率。"
    )


def unresolved_phase(self):
    if self.n == 2:
        return UnresolvedPhase(
            "2.5秒chant参数仅保留已有孤立攻击阶段参考；实际起飞/循环绑定与结束时钟未知，未将其当作固定到达时间。",
            reset_initial=False,
            incomplete=False,
        )


def attach_liftoff(self, result, view):
    if view.clock.phase:
        result["aglna_liftoff_reference"] = {
            "chant_duration_parameter_seconds": self.bb["chant_duration"],
            "nominal_skill_duration_parameter_seconds": self.skill["duration"],
            "actual_takeoff_seconds": None,
            "lifecycle_binding_verified": False,
            "cast_attack_phase_reference": view.full["aglna_attack_phase_reference"],
            "window_attack_phase_reference": view.shown["aglna_attack_phase_reference"],
        }
        from rouge.engine.uncertain_sources import mask_pending_damage

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["timing"]["phase_clock_unbound"] = True
        result["complete"] = False
        result["estimate"]["complete"] = False
