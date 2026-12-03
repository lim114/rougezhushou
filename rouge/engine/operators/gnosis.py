from rouge.engine.combat import UnresolvedPhase
from rouge.engine.timing import frame_time


def attack(plan):
    status = plan.combat.option("cold_state", 0, maximum=2, integer=True)
    fragile = (
        plan.combat.talent("坚冰", "damage_scale_freeze", 1)
        if status == 2
        else plan.combat.talent("坚冰", "damage_scale_cold", 1)
        if status == 1
        else 1
    )
    res = max(0, plan.combat.enemy_res - (15 if status == 2 else 0))

    def frost(raw, count, name, event_times=None):
        per = plan.combat.hit(raw, "magic", resistance=res) * fragile
        item = {"name": name, "damage_type": "magic", "hits": count, "per_hit": per, "total": per * count}
        if event_times is not None:
            item["times_seconds"] = event_times
        plan.components.append(item)

    if plan.normal:
        events = plan.attack_times()
        frost(plan.attack, len(events), "普通攻击", events)
    elif plan.combat.n == 1:
        plan.mode = "next_attack"
        plan.duration = plan.interval if plan.window is None else plan.window
        # Two animation events exist, but their S1 binding and relative
        # clock are not verified. Use acquisition only as a source guard.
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
        frost(plan.attack * plan.bb["atk_scale"], 2 if events else 0, "高速思考")
    elif plan.combat.n == 2:
        plan.mode = "instant"
        plan.duration = 0
        available = (
            plan.timeline.options.get("target_disappears_seconds") != 0
            and plan.timeline.options.get("target_windows") != []
            and (plan.window is None or plan.window > 0)
            and (
                plan.timeline.mode != "frames"
                or (plan.timeline.selectable(0) and not plan.timeline.unavailable(0))
            )
        )
        frost(plan.attack * plan.bb["atk_scale"], 1 if available else 0, "零度爆发")
        if available:
            plan.components[-1]["instant_event"] = True
    else:
        events = plan.attack_times()
        frost(plan.attack, len(events), "失温症攻击", events)
        if plan.combat.s.get("frozen_at_skill_end", True) and (
            plan.window is None or plan.window >= plan.combat.skill["duration"]
        ):
            disappears = plan.timeline.options.get("target_disappears_seconds")
            # A target absent before the nominal end cannot receive
            # this conditional terminal source. Equal-frame order is
            # unresolved; do not turn it into a known zero.
            alive = disappears is None or frame_time(disappears) >= frame_time(plan.combat.skill["duration"])
            frost(plan.attack * plan.bb["atk_scale"], 1 if alive else 0, "失温症终结")
            plan.components[-1]["terminal_clock_verified"] = False
            plan.components[-1]["nominal_terminal_seconds"] = plan.combat.skill["duration"]
            if disappears is not None and frame_time(disappears) == frame_time(plan.combat.skill["duration"]):
                plan.components[-1]["actual_total"] = None
    plan.combat.notes.append(
        "寒冷/冻结易伤按所选全程状态估算；不把首击后的寒冷倒推至首击。冻结法抗-15与脆弱分开结算。"
    )
    if plan.combat.gnosis_isw_a_reference:
        from rouge.engine.gnosis_module_reference import preserve_plan

        preserve_plan(
            plan.components,
            plan.combat.gnosis_isw_a_reference,
            window=plan.window,
            target_lifetime=plan.timeline.options.get("target_disappears_seconds"),
            per_tick=plan.combat.hit(
                plan.attack * plan.combat.gnosis_isw_a_reference["dot_parameters"]["atk_scale"],
                "magic",
                resistance=res,
            )
            * fragile,
        )


def unresolved_phase(self):
    if self.n == 1:
        return UnresolvedPhase(
            "高速思考两段的实际技能绑定、间隔及结束/阻回相位未核验；不把两段当同刻命中或套用常规攻击结束，完整持续和周期未知。",
            reset_initial=True,
            incomplete=True,
        )


def attach_cast(self, result, view):
    if self.s["operator"] == "char_206_gnosis" and self.n == 3 and self.s.get("frozen_at_skill_end", True):
        cast = next((c for c in view.full["components"] if c["name"] == "失温症终结"), None)
        observed = next((c for c in view.shown["components"] if c["name"] == "失温症终结"), None)
        result["gnosis_terminal_reference"] = {
            "nominal_skill_end_seconds": self.skill["duration"],
            "terminal_clock_verified": False,
            "freeze_removal_order_verified": False,
            "conditional_terminal_damage": cast["per_hit"] if cast else None,
            "source_possible": {
                "cast": bool(cast and cast["hits"]),
                "window": bool(observed and observed["hits"]),
            },
            "same_frame_disappearance_unresolved": bool(cast and "actual_total" in cast),
        }
        if cast and "actual_total" in cast:
            result["known_damage_subtotals"] = {
                key: (
                    value - cast["total"]
                    if value is not None and key in ("total_damage", "phase_damage", "cycle_damage")
                    else value
                )
                for key, value in result["estimate"]["skill"].items()
                if key in ("total_damage", "phase_damage", "cycle_damage", "cycle_dps")
            }
            subtotal = result["known_damage_subtotals"]
            subtotal["window_damage"] = view.shown["damage"] - (observed["total"] if observed else 0)
            subtotal["window_dps"] = (
                subtotal["window_damage"] / view.shown["duration"] if view.shown["duration"] else None
            )
            subtotal["cycle_dps"] = (
                subtotal["cycle_damage"] / view.output.cycle if view.output.cycle else None
            )
            for key in ("total_damage", "phase_damage", "cycle_damage", "cycle_dps"):
                result["estimate"]["skill"][key] = None
            if observed and observed["hits"]:
                result["total_damage"] = None
                result["estimate"]["skill"]["window_dps"] = None
            result["complete"] = False
            result["estimate"]["complete"] = False
        result["estimate"]["notes"].append(
            "失温症终结按给定技能结束时冻结条件列伤害参考；名义持续参数不证明实际结束当帧、冻结移除顺序或同帧消失顺序。"
        )
    if view.clock.phase:
        cast = next(c for c in view.full["components"] if c["name"] == "高速思考")
        observed = next(c for c in view.shown["components"] if c["name"] == "高速思考")
        result["gnosis_s1_reference"] = {
            "two_hit_damage_reference": cast["per_hit"] * 2,
            "per_hit_damage_reference": cast["per_hit"],
            "source_possible": {"cast": bool(cast["hits"]), "window": bool(observed["hits"])},
            "relative_hit_times_seconds": None,
            "multi_event_binding_verified": False,
            "source_acquisition_times": {
                "cast": [t for stream in view.full["timing"]["streams"] for t in stream["times_seconds"]],
                "window": [t for stream in view.shown["timing"]["streams"] for t in stream["times_seconds"]],
            },
        }
        if cast["hits"]:
            result["estimate"]["skill"]["total_damage"] = None
        if observed["hits"]:
            result["total_damage"] = None
            result["estimate"]["skill"]["window_dps"] = None
            observed["actual_total"] = None
        result["complete"] = False
        result["complete_definition"] = "高速思考两段只列条件伤害参考；实际两段时间和完整结束/周期未核验。"
