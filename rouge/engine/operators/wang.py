def attack(plan):
    if plan.normal:
        plan.regular()
    else:
        plan.mode = "triggered_ammo" if plan.combat.n == 3 else "instant"
        plan.duration = 0 if plan.window is None else plan.window
        lines = plan.combat.option("connected_stones", 1, maximum=3, integer=True)
        factor = 1 + lines * plan.combat.talent("料敌机先", "attack@per_atk_scale")
        resistance = max(
            0,
            plan.combat.enemy_res
            - lines * plan.combat.talent("料敌机先", "attack@per_magic_resist_penetrate_fixed"),
        )
        count = plan.combat.option("trap_triggers", 1, maximum=1000, integer=True)
        if plan.combat.n == 1:
            ticks = plan.combat.option("trap_dot_ticks", 6, maximum=7, integer=True)
            plan.emit(
                "取势棋子持续伤害",
                plan.attack * plan.bb["attack@atk_scale"] * factor,
                "magic",
                count * ticks,
                resistance=resistance,
            )
        else:
            plan.emit(
                "棋子触发",
                plan.attack * plan.bb.get("attack@atk_scale", plan.bb.get("atk_scale")) * factor,
                "magic",
                count,
                resistance=resistance,
            )
        if plan.combat.n == 3 and plan.window is None:
            plan.duration = plan.combat.s.get("skill_duration_seconds")
        rows = [("主动获得棋子参数", plan.bb["cnt"], "枚"), ("声明当前目标棋子触发次数", count, "次")]
        if plan.combat.n == 1:
            rows += [
                ("持续伤害时长参数", plan.bb["attack@sluggish"], "秒"),
                ("声明每次触发跳数情景", ticks, "次"),
            ]
        if plan.combat.n == 3:
            rows += [("弹药数量参数", plan.bb["trigger_time"], "发")]
        plan.unbound_cast_reference = {
            "kind": "wang_traps",
            "parameter_rows": rows,
            "notes": [
                "主动获得棋子不产生对敌直接伤害，也不证明被动触发；手动触发/跳数只给条件参考，不归入完整主动施放。",
                "连线与法抗穿透保留已有条件参考；首跳/刷新、棋子部署/进入地块及弹药创建消耗时钟未知，持续参数不扩长观察窗口。",
            ],
        }
        plan.combat.notes.append(
            "主动资源获取与被动棋子触发分开；所选触发/跳数不生成实际时钟，弹药耗尽不由攻速推导。"
        )
