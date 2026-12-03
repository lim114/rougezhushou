from rouge.engine.attribute_limits import effective_attack_speed


def attack(plan):
    if plan.normal:
        plan.regular()
    else:
        plan.mode = "ammo"
        ammo = plan.bb["attack@trigger_time"]
        cost = 5 if plan.combat.n == 3 else 1
        if plan.combat.n == 2 and plan.combat.s.get("steal_success", True):
            plan.speed_reference += plan.bb["steal"]
            plan.speed = effective_attack_speed(plan.speed_reference)
            plan.interval = (plan.combat.a["interval"] + plan.bb["base_attack_time"]) * 100 / plan.speed
            ammo += plan.bb["addtional_ammo_each"]
        plan.duration = ammo / cost * plan.interval
        from rouge.data_ref.relic_events import ammunition_rounds

        plan.ammo_rounds = ammunition_rounds(
            ammo, cost, plan.combat.s, minimum_interval=plan.interval * plan.speed / 600
        )
        plan.duration = plan.ammo_rounds * plan.interval
        if plan.window is not None:
            plan.duration = min(plan.duration, plan.window)
        no_current_target = plan.combat.n == 3 and plan.timeline.options.get("target_disappears_seconds") == 0
        if no_current_target:
            plan.emit("技能攻击", plan.attack * plan.bb["attack@atk_scale"], "physical", 0, event_times=[])
        else:
            plan.regular(scale=plan.bb["attack@atk_scale"], times=cost)
        consumed = 0 if no_current_target else plan.attacks() * cost
        per = plan.combat.hit(plan.attack * plan.combat.talent("火力电台", "aoe_atk_scale"), "physical")
        prob = plan.combat.talent("火力电台", "prob")
        plan.components.append(
            {
                "name": "火力电台期望轰炸",
                "damage_type": "physical",
                "hits": consumed * prob,
                "per_hit": per,
                "total": per * consumed * prob,
            }
        )
        if plan.combat.n == 3 and plan.combat.s.get("delivery_coordinate", True):
            plan.emit("投递坐标轰炸", plan.attack * plan.bb["attack@cannon_atk_scale"], "physical", 1)
            from rouge.engine.uncertain_sources import preserve_unplaced_sources

            plan.external_event_reference = {
                **preserve_unplaced_sources(
                    [plan.components[-1]],
                    window=plan.window,
                    target_lifetime=plan.timeline.options.get("target_disappears_seconds"),
                ),
                "kind": "angel_coordinate_bomb",
                "parameter_rows": [("投递坐标轰炸倍率参数", plan.bb["attack@cannon_atk_scale"], "倍")],
                "notes": [
                    "投递坐标存在时列一次物理溅射的单目标条件伤害；立即对该处轰炸不证明目标覆盖或实际命中帧。",
                    "本体供靶/打断窗口不定位坐标轰炸；实际覆盖、碰撞及阶段归属未核验，弹药攻击参考单独保留。",
                ],
            }
        plan.emit(
            "火力电台本体生命回复",
            plan.combat.stats["hp"] * plan.combat.talent("火力电台", "hp_ratio"),
            "regeneration",
            consumed,
        )
    plan.combat.notes.append(
        "火力电台按每发弹药触发期望值分项，不把生命回复与屏障计作直接治疗；其他友方耗弹触发需要独立记录，未默认累加。"
    )


def apply_talents(self):
    if self.skill["duration_type"] == "AMMO":
        self.atk_bonus += self.talent("铳弹协约", "atk") * self.talent("铳弹协约", "mult", 2)
