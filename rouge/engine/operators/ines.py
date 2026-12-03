from rouge.engine.attribute_limits import effective_attack_speed
from rouge.engine.combat import UnresolvedPhase


def attack(plan):
    if plan.normal:
        plan.regular()
    elif plan.combat.n == 1:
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
        plan.emit("淬影突袭物理攻击", plan.attack, "physical", len(events), event_times=events)
        plan.emit("淬影突袭持续法术", plan.attack * plan.bb["bleed_atk_scale"], "magic", 0)
        if events:
            plan.components[-1]["actual_total"] = None
    elif plan.combat.n == 2:
        # Each successful attack adds 7 ASPD up to 70, not 70 from the first hit.
        if plan.timeline.mode == "frames":
            events = plan.timeline.attacks(
                plan.duration,
                plan.interval,
                plan.speed,
                attribute_speed=plan.speed_reference,
                ramp=(plan.bb["attack@steal_atk_speed"], plan.bb["attack@steal_atk_speed_max"]),
            )["times_seconds"]
            count = len(events)
        else:
            elapsed = 0
            count = 0
            events = None
            while plan.timeline.options.get("target_disappears_seconds") != 0:
                current = effective_attack_speed(
                    plan.speed_reference
                    + min(count * plan.bb["attack@steal_atk_speed"], plan.bb["attack@steal_atk_speed_max"])
                )
                elapsed += plan.combat.a["interval"] * 100 / current
                if elapsed > plan.duration + 1e-9:
                    break
                count += 1
        plan.emit("暗夜无明递增攻速攻击", plan.attack, "physical", count, event_times=events)
    else:
        plan.mode = "deployment"
        if plan.combat.s.get("ines_first_deployment", False):
            plan.duration = 0
            plan.combat.notes.append("伊内丝首次部署仅放置影哨后离场，没有此次技能攻击。")
        else:
            # The recalled shadow crosses an independent path. The
            # owner attack windows do not locate that collision.
            plan.emit("收回影哨", plan.attack * plan.bb["atk_scale"], "physical", 1)
            from rouge.engine.uncertain_sources import preserve_unplaced_sources

            plan.external_event_reference = {
                **preserve_unplaced_sources(
                    [plan.components[-1]],
                    window=plan.window,
                    target_lifetime=plan.timeline.options.get("target_disappears_seconds"),
                ),
                "kind": "ines_shadow_return",
                "parameter_rows": [("穿过敌人数上限参数", plan.bb["max_target"], "名")],
                "notes": [
                    "收回影哨列单个穿过目标的条件伤害；立刻收回不证明路径碰撞发生在开启当帧。",
                    "本体供靶/打断窗口不代表影哨路径覆盖；实际路径、碰撞及施放归属未核验，未叠加到完整输出。",
                ],
            }
            if plan.timeline.options.get("target_disappears_seconds") == 0:
                plan.emit("技能攻击", plan.attack, "physical", 0, event_times=[])
            else:
                plan.regular()


def apply_talents(self):
    self.atk_flat = self.talent("影织", "steal_atk") * self.option(
        "stolen_enemy_count", 1, maximum=100, integer=True
    )


def unresolved_phase(self):
    if self.n == 1:
        return UnresolvedPhase(
            "淬影突袭持续法术首跳、刷新和技能结束/阻回未核验，3秒参数不证明实际跳数或完整周期。",
            reset_initial=True,
            incomplete=False,
        )


def attach_dot(self, result, view):
    if view.clock.phase:
        dot = next(c for c in view.full["components"] if c["name"] == "淬影突袭持续法术")
        result["ines_dot_reference"] = {
            "per_second_damage_reference": dot["per_hit"],
            "duration_parameter_seconds": self.bb["bleed_duration"],
            "interval_description_seconds": 1,
            "actual_first_tick_seconds": None,
            "actual_tick_count": None,
            "refresh_order_verified": False,
            "dot_stacks": False,
            "source_possible": {
                "cast": "actual_total" in dot,
                "window": any(
                    "actual_total" in c for c in view.shown["components"] if c["name"] == "淬影突袭持续法术"
                ),
            },
        }
        from rouge.engine.uncertain_sources import mask_pending_damage

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["complete"] = False
        result["estimate"]["complete"] = False
