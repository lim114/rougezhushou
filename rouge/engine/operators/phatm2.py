from rouge.engine.combat import UnresolvedPhase
from rouge.engine.timing import phase_totals


def attack(plan):
    ep = plan.combat.talent("形为心役", "attack@ep_damage_ratio")
    if not plan.normal and plan.combat.n == 1:
        from rouge.engine.multi_melee import wine_s1

        plan.mode = "next_attack"
        plan.duration = plan.interval if plan.window is None else plan.window
        stream = wine_s1(
            plan.timeline, plan.interval, plan.speed, plan.speed_reference, plan.bb["times"], plan.window
        )
        times = stream["emitted_times_seconds"] if plan.window is None else stream["times_seconds"]
        plan.emit("暗夜回声", plan.attack * plan.bb["atk_scale"], "magic", len(times), event_times=times)
        # The target buff callback is verified, but first attachment,
        # blackboard initialization and refresh are not. Preserve the
        # source amount; the finisher masks dependent burst totals.
        events = [(time, plan.attack * ep) for time in times]
        if plan.attack * ep > 0 and plan.combat.option("enemy_buildup_resistance", 0, maximum=100) < 100:
            break_end = 10 if plan.combat.s.get("enemy_in_neural_break") else 0
            plan.neural_binding_seeds = [t for t in times if t >= break_end]
    else:
        if not plan.normal and plan.combat.n == 2:
            plan.mode = "infinite"
            plan.duration = plan.window if plan.window is not None else 30
        plan.regular("magic")
        events = [(t, plan.attack * ep) for t in plan.components[-1]["times_seconds"]]
        if not plan.normal and plan.combat.n == 2:
            bait = plan.combat.option("bait_triggers", 0, maximum=100, integer=True)
            if bait:
                # Trigger count alone establishes neither placement ATK
                # nor retreat time, first tick, refresh or overlap.
                # In particular 25s is not a documented trigger cadence.
                plan.combat.notes.append(
                    "本能的召唤诱饵触发次数不提供部署攻击快照、退场时刻或持续效果首跳；未排程诱饵法伤/损伤，不能按固定25秒间隔生成事件。"
                )
    if not plan.normal:
        incoming = plan.combat.option("enemy_attack_count", 0, maximum=10000, integer=True)
        # A count contains no attack timestamps. Evenly placing the
        # events can invent a burst or a S3 seed before any real hit.
        plan.neural_incoming_pending = bool(
            incoming
            and plan.combat.talent("堕梦", "value") > 0
            and plan.combat.option("enemy_buildup_resistance", 0, maximum=100) < 100
            and plan.duration > 0
            and plan.timeline.selectable_lifetime(0)
        )
        if plan.combat.n == 3:
            # The original description requires prior neural damage
            # by this operator during the skill. Interval=1 does not
            # establish first tick, refresh or post-burst lifecycle.
            if plan.combat.option("enemy_buildup_resistance", 0, maximum=100) < 100:
                plan.neural_secondary_seeds = [t for t, amount in events if amount > 0 and t < plan.duration]
    total_ep = sum(amount for _, amount in events)
    plan.neural_events = events
    plan.emit("潜在神经损伤积累（不是生命伤害）", total_ep, "buildup", 1)
    if not plan.normal and plan.combat.n == 1:
        plan.components[-1]["name"] = "未计束缚倍率的损伤基础参考（不是生命伤害）"
        plan.components[-1]["binding_multiplier_applied"] = False
    plan.combat.neural(
        events,
        plan.components,
        1 + (plan.bb.get("talent@ep_break_recover_speed", 0) if not plan.normal else 0),
    )
    plan.combat.notes.append(
        "神经损伤独立积累：普通/精英阈值1000、领袖2000，爆发造成6000元素伤害；爆发冷却内不继续积累。只计本体和指定诱饵事件，不将全场麻痹/牢笼触发凭空加入。"
    )


def unresolved_phase(self):
    if self.n == 1:
        return UnresolvedPhase(
            "暗夜回声单次两段与观察窗口采用原版动作参考；当前客户端首伤相位、技能结束与解除阻回尚未闭合，持续时间、结束后充能及周期输出保持未知。",
            reset_initial=True,
            incomplete=True,
        )


def attach_bait(self, result, view):
    bait_triggers = (
        int(self.option("bait_triggers", 0, maximum=100, integer=True))
        if self.s["operator"] == "char_1042_phatm2" and self.n == 2
        else 0
    )
    if bait_triggers:
        alive = self.s.get("timing", {}).get("target_disappears_seconds") != 0
        cast_bursts = [c for c in view.full["components"] if c["name"] == "神经损伤爆发"]
        result["neural_bait_reference"] = {
            "skill": "本能的召唤",
            "triggers_requested": bait_triggers,
            "attack_snapshot": "deployment",
            "snapshot_attack": None,
            "duration_seconds": self.bb["buff_time"],
            "tick_interval_seconds": self.bb["interval_damage"],
            "arts_attack_scale": self.bb["atk_scale"],
            "buildup_attack_ratio": self.bb["ep_damage_ratio_token"],
            "buildup_ignores_resistance": True,
            "first_tick_seconds": None,
            "events_scheduled": False,
            "affected_damage_phases": {
                "cast": alive and view.full["duration"] > 0,
                "window": alive and view.shown["duration"] > 0,
                "cycle": alive and view.output.cycle is not None,
            },
            "excluded_burst_damage": {
                "cast": sum(c["total"] for c in cast_bursts),
                "phase": phase_totals(cast_bursts, view.clock.duration)[0]
                if view.clock.duration is not None
                else 0,
                "window": sum(c["total"] for c in view.shown["components"] if c["name"] == "神经损伤爆发"),
                "cycle": view.output.cycle_neural_burst_damage,
            },
        }
