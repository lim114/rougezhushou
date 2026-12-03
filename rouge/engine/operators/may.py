from rouge.engine.timing import FPS, frame_time


def attack(plan):
    if plan.combat.n == 1 and not plan.normal:
        plan.mode = "next_attack"
        plan.duration = plan.interval if plan.window is None else plan.window
        scale = plan.bb["atk_scale"]
        # One next attack may acquire its target long after the nominal
        # interval. Keep the user's observation and the full search apart.
        horizon = 3600 if plan.window is None else plan.window
        if (
            plan.timeline.options.get("target_disappears_seconds") == 0
            or plan.timeline.options.get("target_windows") == []
        ):
            horizon = 0
        # A fully blocked observation is a known absence in either
        # mode; this does not add general continuous acquisition timing.
        blocked_until = 0
        for begin, end in plan.timeline.blocked:
            if begin > blocked_until:
                break
            blocked_until = max(blocked_until, end)
        if blocked_until >= frame_time(horizon):
            horizon = 0
        stream = plan.timeline.attacks(
            horizon, plan.interval, plan.speed, attribute_speed=plan.speed_reference, limit=1
        )
        events = (
            stream.get("emitted_times_seconds", stream["times_seconds"])
            if plan.window is None
            else stream["times_seconds"]
        )
        if plan.window is None and not stream["release_frames"]:
            plan.duration = None
    else:
        scale = 1
        events = plan.attack_times()
    count = min(1, len(events)) if plan.mode == "next_attack" else len(events)
    per_hit = plan.combat.hit(plan.attack * scale, "physical")
    plan.components.append(
        {
            "name": "普攻" if plan.normal else plan.combat.skill["name"],
            "damage_type": "physical",
            "hits": count,
            "per_hit": per_hit,
            "total": count * per_hit,
            "times_seconds": events[:count],
        }
    )


def apply_talents(self):
    self.atk_bonus += self.talent("维多利亚探员", "atk")
    self.as_bonus += self.talent("维多利亚探员", "attack_speed")


def attach_airborne(self, result, view):
    if self.s["operator"] == "char_133_mm" and self.n == 1:
        # Preserve the established ordinary-action/explicit-preview clock as
        # a parameter example before protecting the unverified actual bind.
        skill_result = result["estimate"]["skill"]
        clock_keys = (
            "initial_seconds",
            "duration_seconds",
            "recharge_seconds",
            "cycle_seconds",
            "total_damage",
            "phase_damage",
            "cycle_damage",
            "cycle_dps",
            "cycle_healing",
            "cycle_hps",
        )
        parameter_clock = {key: skill_result[key] for key in clock_keys}
        parameter_clock["recharge_streams"] = result["timing"]["recharge_streams"]
        result["mei_s1_reference"] = {
            "per_hit_damage_reference": next(
                c["per_hit"] for c in view.full["components"] if c["name"] == view.clock.sp["name"]
            ),
            "attack_scale_parameter": self.bb["atk_scale"],
            "sluggish_duration_parameter_seconds": self.bb["sluggish"],
            "source_possible": {
                "cast": any(c["hits"] for c in view.full["components"]),
                "window": any(c["hits"] for c in view.shown["components"]),
            },
            "source_acquisition_times": {
                "cast": [
                    f / FPS
                    for stream in view.full["timing"]["streams"]
                    for f in stream.get("emitted_release_frames", stream["release_frames"])
                ],
                "window": [
                    f / FPS
                    for stream in view.shown["timing"]["streams"]
                    for f in stream.get("emitted_release_frames", stream["release_frames"])
                ],
            },
            "impact_times_reference": {
                "cast": [t for c in view.full["components"] for t in c.get("times_seconds", [])],
                "window": [t for c in view.shown["components"] for t in c.get("times_seconds", [])],
            },
            "parameter_clock_reference": parameter_clock,
            "parameter_clock_binding_verified": False,
            "skill_binding_verified": False,
            "actual_cast_end_seconds": None,
        }
        for plan in (view.full, view.shown):
            for component in plan["components"]:
                component.pop("times_seconds", None)
                component["timing_reference"] = (
                    "next attack conditional reference; actual S1 binding unverified"
                )
                if component["hits"]:
                    component["actual_total"] = None
        from rouge.engine.uncertain_sources import mask_pending_damage

        mask_pending_damage(result, view.full, view.shown, None, None, None)
        for key in (
            "duration_seconds",
            "phase_damage",
            "phase_healing",
            "recharge_seconds",
            "cycle_seconds",
            "cycle_damage",
            "cycle_dps",
            "cycle_healing",
            "cycle_hps",
        ):
            skill_result[key] = None
        skill_result["initial_seconds"] = 0.0 if view.clock.initial >= view.clock.sp["sp_cost"] else None
        result["timing"]["recharge_streams"] = []
        result["timing"]["parameter_clock_only"] = True
        result["timing"]["phase_clock_unbound"] = True
        result["complete"] = False
        result["estimate"]["complete"] = False
        result["estimate"]["notes"].append(
            "麻痹弹有效出手采用已有常规动作参考；原版Attack_Loop及手动时序的充能算例保留，实际S1动作绑定、结束/阻回与完整周期未知。"
        )
