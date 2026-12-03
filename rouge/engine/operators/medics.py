from rouge.engine.attribute_limits import effective_attack_speed
from rouge.engine.combat import UnresolvedPhase


def attack(plan):
    if (
        plan.op == "char_298_susuro"
        and "微创治疗" in plan.combat.tv
        and isinstance(plan.combat.s.get("low_cost_healing_target"), str)
    ):
        raise ValueError("low_cost_healing_target 不接受文本条件；请使用布尔值。")
    recipient_factor = (
        plan.combat.talent("微创治疗", "heal_scale", 1)
        if (plan.op == "char_298_susuro" and plan.combat.s.get("low_cost_healing_target"))
        else 1
    )
    if plan.combat.susuro_module_healing_reference:
        recipient_factor *= plan.combat.susuro_module_healing_reference["factor"] or 1
    guardian_factor = (
        (plan.combat.guardian_module_healing_reference["factor"] or 1)
        if plan.combat.guardian_module_healing_reference
        else 1
    )
    if plan.normal and plan.op == "char_298_susuro":
        plan.regular("healing", scale=recipient_factor, times=min(1, plan.healing_targets), name="普通治疗")
    elif plan.normal:
        if plan.op == "char_196_sunbr":
            prob = plan.combat.talent("平底锅专精", "prob")
            scale = plan.combat.talent("平底锅专精", "atk_scale", 1)
            events = plan.attack_times()
            for name, raw, weight in (
                ("普攻期望", plan.attack, 1 - prob),
                ("平底锅专精期望", plan.attack * scale, prob),
            ):
                plan.emit(name, raw, "physical", len(events) * weight, event_times=list(events))
                plan.components[-1]["event_amounts"] = [
                    plan.components[-1]["per_hit"] * weight for _ in events
                ]
        else:
            plan.regular(name="普通攻击")
    elif plan.op == "char_298_susuro":
        plan.regular("healing", scale=recipient_factor, times=min(1, plan.healing_targets))
        if plan.combat.n == 2:
            plan.combat.notes.append("深度治疗整场最多开启两次；周期指标仅描述尚可再次开启时的一轮。")
    elif plan.combat.n == 1:
        plan.mode = "next_attack"
        plan.duration = plan.interval if plan.window is None else plan.window
        recipients = min(1, plan.healing_targets) if plan.duration > 0 else 0
        plan.emit(
            "治疗替代下次攻击", plan.attack * plan.bb["heal_scale"] * guardian_factor, "healing", recipients
        )
        if recipients:
            plan.components[-1]["actual_total"] = None
    elif plan.op == "char_196_sunbr":
        stream = plan.timeline.attacks(
            plan.duration,
            plan.interval,
            plan.speed,
            attribute_speed=plan.speed_reference,
            start_delay=plan.bb["disarm"],
            target_scope="friendly",
        )
        events = (
            stream.get("emitted_times_seconds", stream["times_seconds"])
            if plan.window is None
            else stream["times_seconds"]
        )
        events = [t for t in events for _ in range(int(min(1, plan.healing_targets)))]
        plan.emit("技能攻击", plan.attack * guardian_factor, "healing", len(events), event_times=events)
        plan.combat.notes.append("食粮烹制先停止攻击烹饪，再按特殊间隔治疗。")
    elif plan.combat.n == 2:
        plan.regular("healing", scale=guardian_factor, times=min(2, plan.healing_targets))
    else:
        if isinstance(plan.combat.s.get("enemy_on_sown_tile"), str):
            raise ValueError("enemy_on_sown_tile 不接受文本条件；请使用布尔值。")
        if plan.combat.s.get("enemy_on_sown_tile"):
            plan.attack += plan.combat.base * plan.bb["e_atk"]
            plan.speed_reference += plan.bb["e_attack_speed"]
            plan.speed = effective_attack_speed(plan.speed_reference)
            plan.interval = plan.combat.a["interval"] * 100 / plan.speed
        plan.regular(name="本体攻击")
        plan.regular("healing", scale=guardian_factor, times=min(1, plan.healing_targets), name="同步治疗")
    if plan.op == "char_2025_shu" and not plan.normal:
        plan.combat.notes.append("播种地块生命回复与庇护不混入直接技能治疗；四岁/三职业等条件按所选情景。")


def apply_talents(self):
    if self.s.get("three_professions"):
        self.hp_bonus += self.talent("天有四时", "max_hp")
    if self.s.get("three_same_profession"):
        self.as_bonus += self.talent("天有四时", "attack_speed")
    if "天有四时" in self.tv and isinstance(self.s.get("four_sui"), str):
        raise ValueError("four_sui 不接受文本条件；请使用布尔值。")
    if "天有四时" in self.tv:
        for field in ("three_professions", "three_same_profession"):
            if isinstance(self.s.get(field), str):
                raise ValueError(field + " 不接受文本条件；请使用布尔值。")
    if self.s.get("four_sui"):
        self.atk_bonus += self.talent("天有四时", "atk")
        if self.talent("天有四时", "sp") > 0:
            # A discrete talent interval is not a natural SP rate.
            # The original selector does not establish its first pulse,
            # owner clock, reset or credit during skill lockout.
            self.shu_periodic_sp_reference = {
                "interval_seconds_parameter": self.talent("天有四时", "interval"),
                "sp_per_pulse_parameter": self.talent("天有四时", "sp"),
                "attack_bonus_parameter": self.talent("天有四时", "atk"),
                "first_tick_seconds": None,
                "actual_tick_times_seconds": None,
                "clock_origin": None,
                "reset_rule": None,
                "blocked_credit_rule": None,
                "native_attachment_verified": False,
                "clock_verified": False,
                "events_scheduled": False,
                "source_commit": "a550f5e048bb94e7cdefc6eb97a4091f0c4c7add",
                "source_selector": "character_table.char_2025_shu.talents[1].candidates[0]",
            }


def unresolved_phase(self):
    if self.n == 1:
        return UnresolvedPhase(
            "治疗替代下次攻击只列符合条件的单次友方治疗参考；实际友方获取、判断阈值、结束及多充能链未知，不使用敌方供靶时钟。",
            reset_initial=False,
            incomplete=False,
        )


def attach_next_heal(self, result, view):
    if view.clock.phase:
        heal = next(c for c in view.full["components"] if c["name"] == "治疗替代下次攻击")
        result["next_attack_healing_reference"] = {
            "per_heal_reference": heal["per_hit"],
            "recipient_limit": 1,
            "recipient_condition_reference": "附近生命不足一半的友方"
            if self.s["operator"] == "char_2025_shu"
            else "附近友方",
            "charge_count_parameter": self.bb["ct"],
            "actual_acquisition_times_seconds": None,
            "source_possible": {
                "cast": "actual_total" in heal,
                "window": any("actual_total" in c for c in view.shown["components"]),
            },
            "skill_end_seconds": None,
            "multi_charge_chain_verified": False,
        }
        from rouge.engine.uncertain_sources import mask_pending_healing

        mask_pending_healing(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["complete"] = False
        result["estimate"]["complete"] = False
