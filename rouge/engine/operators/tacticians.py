from rouge.engine.timing import FPS


def attack(plan):
    if not plan.normal and plan.op == "char_1038_whitw2" and plan.combat.n == 1:
        plan.mode = "switch"
        plan.duration = plan.window if plan.window is not None else 30
    plan.regular("magic", name="本体攻击")
    trait_candidates = (plan.combat.p.get("trait") or {}).get("candidates") or []
    base_trait = (
        {b["key"]: b["value"] for b in trait_candidates[-1]["blackboard"]} if trait_candidates else {}
    )
    from rouge.data_ref.drone_traits import selected_drone_trait

    trait = selected_drone_trait(plan.combat.p, plan.combat.s, plan.combat.module_parts)
    if trait != base_trait:
        plan.drone_trait_reference = {
            "module_id": plan.combat.s.get("module_id"),
            "module_level": plan.combat.s.get("module_level"),
            "parameters": trait,
            "independent_clock_verified": False,
            "live_panel_verified": False,
        }
        plan.combat.notes.append(
            "浮游单元暖机参数采用已核对且满足培养门槛的模组直接特性覆盖；实际独立单元时序、重选目标重置和当前热更新仍未核验。"
        )
    lower = trait.get("init_atk_scale", 0.2)
    step = trait.get("delta_atk_scale", 0.15)
    upper = trait.get("max_atk_scale", 1.1)
    drone_count = 1 + (
        0
        if plan.normal
        else (1 if plan.op == "char_1038_whitw2" and plan.combat.n == 1 else plan.bb.get("attack@cnt", 0))
    )
    elapsed = plan.combat.option("deployment_elapsed_seconds", 0, maximum=3600)
    head_interval = plan.combat.talent("头狼", "interval", 20)
    headwolf = plan.op == "char_1038_whitw2" and "头狼" in plan.combat.tv
    starting = plan.combat.option("drone_warmup_hits", 0, maximum=100, integer=True)
    if plan.op == "char_1038_whitw2" and plan.combat.n == 3:
        # Special S3 units acquire enemies independently. Neither the
        # unlabeled attack@times nor suppressed owner attempts prove
        # arrival, actual hits, warmup, or their return-phase clock.
        plan.emit("特殊浮游单元条件参考", plan.attack * lower, "magic", 0)
        disappears = plan.timeline.options.get("target_disappears_seconds")
        if plan.duration > 0 and (disappears is None or disappears > plan.timeline.offset / FPS):
            plan.components[-1]["actual_total"] = None
    else:
        for i, event_time in enumerate(plan.attack_times()):
            time = elapsed + plan.timeline.offset / FPS + event_time
            ceiling = upper * (
                plan.combat.talent("头狼", "scale", 1) if headwolf and time >= head_interval else 1
            )
            units = drone_count + (1 if headwolf and time >= 3 * head_interval else 0)
            scale = min(ceiling, lower + step * (starting + i))
            plan.emit("浮游单元", plan.attack * scale, "magic", units, event_times=[event_time] * int(units))
            plan.components[-1]["timing_reference"] = "owner_attack_clock; independent drone clock unverified"
    if not plan.normal and plan.op == "char_1038_whitw2" and plan.combat.n == 3:
        # Aura is around globally pursuing drones. Owner range windows
        # cannot prove its coverage, and a per-second description does
        # not establish the first tick or count at an arbitrary boundary.
        plan.emit("狼群光环（不叠加）", plan.attack * plan.bb["attack@magic_atk_scale"], "magic", 0)
        if plan.duration > 0 and plan.timeline.options.get("target_disappears_seconds") != 0:
            plan.components[-1]["actual_total"] = None
    if plan.op == "char_1038_whitw2" and plan.combat.n == 3:
        plan.combat.notes.append(
            "特殊浮游单元的到达、独立命中、同目标暖机和返回阶段连续性未知；不解释无语义绑定的attack@times参数，也不从本体事件推进暖机。"
        )
    else:
        plan.combat.notes.append(
            "浮游单元连续命中同一目标逐击增长，不按开局满倍率；每次情景从指定暖机命中数开始。本体与单元共享局外命中时间参考用于阶段截断；实际独立单元时钟未核验，不模拟弹道追踪或重新索敌。"
        )


def apply_talents(self):
    self.initial_bonus += self.talent("叙拉古的荣幸", "sp")


def attach_drone(self, result, view):
    if self.s["operator"] == "char_1038_whitw2" and self.n == 3:
        aura = next(c for c in view.full["components"] if c["name"] == "狼群光环（不叠加）")
        observed = next(c for c in view.shown["components"] if c["name"] == "狼群光环（不叠加）")
        result["drone_lifecycle_reference"] = {
            "aura_per_tick_damage_reference": aura["per_hit"],
            "aura_interval_description_seconds": 1,
            "aura_first_tick_seconds": None,
            "aura_tick_count": None,
            "aura_coverage_verified": False,
            "aura_stacks": False,
            "aura_source_possible": {"cast": "actual_total" in aura, "window": "actual_total" in observed},
            "global_target_search": True,
            "native_lifecycle_verified": False,
            "unbound_attack_times_parameter": self.bb["attack@times"],
            "arrival_seconds": None,
            "independent_attack_times_seconds": None,
            "same_target_hit_counter": None,
            "return_phase_clock_verified": False,
            "drone_initial_per_hit_reference": next(
                c["per_hit"] for c in view.full["components"] if c["name"] == "特殊浮游单元条件参考"
            ),
            "drone_source_possible": {
                "cast": any(
                    "actual_total" in c
                    for c in view.full["components"]
                    if c["name"] == "特殊浮游单元条件参考"
                ),
                "window": any(
                    "actual_total" in c
                    for c in view.shown["components"]
                    if c["name"] == "特殊浮游单元条件参考"
                ),
            },
        }
        from rouge.engine.uncertain_sources import mask_pending_damage

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["estimate"]["notes"].append(
            "狼群光环围绕独立追敌单元；每秒伤害描述不证明首跳、覆盖或边界，不以本体供靶区间替代单元位置。"
        )
