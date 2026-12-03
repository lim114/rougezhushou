def attack(plan):
    dtype = "weakness" if "形意洞照" in plan.combat.tv else "magic"
    if plan.normal:
        plan.regular(dtype)
    elif plan.combat.n == 1:
        plan.regular(dtype, times=2)
    elif plan.combat.n == 2:
        count = 10 + plan.combat.option("slash_kills", 0, maximum=100, integer=True)
        # Slash counts establish a conditional amount, not a cast-time hit.
        plan.emit("绝影斩击", plan.attack * plan.bb["atk_scale"], dtype, count)
        plan.attack += plan.combat.base * plan.bb["chen3_s2[respawn_buff].atk"]
        plan.regular(dtype, name="斩击后的6秒强化")
        strengthened = plan.components[-1]
        plan.chen_phase_reference = {
            "kind": "post_slash_strengthening",
            "strengthening_duration_parameter_seconds": plan.combat.skill["duration"],
            "attack_bonus_parameter": plan.bb["chen3_s2[respawn_buff].atk"],
            "strengthened_attack_reference": plan.attack,
            "isolated_attack_phase_reference": {
                "phase_seconds": plan.duration,
                "timing": plan.timeline.output(),
                "conditional_damage": strengthened["total"],
                "conditional_hits": strengthened["hits"],
                "per_hit_damage_reference": strengthened["per_hit"],
            },
            "actual_slash_end_seconds": None,
            "actual_strengthening_start_seconds": None,
            "actual_skill_end_seconds": None,
            "phase_clock_verified": False,
        }
        plan.unbound_cast_reference = {
            "kind": "chen_slashes",
            "parameter_rows": [
                ("基础斩击次数参数", 10, "次"),
                ("声明击倒追加斩击次数", count - 10, "次"),
                ("斩击倍率参数", plan.bb["atk_scale"], "倍"),
                ("斩击后强化持续参数", plan.combat.skill["duration"], "秒"),
                ("斩击后攻击力加成参数", plan.bb["chen3_s2[respawn_buff].atk"] * 100, "%"),
            ],
            "notes": ["斩击次数与孤立强化阶段只列条件来源；实际斩击结束、强化起点和普通攻击冷却交接未绑定。"],
        }
        plan.timeline.streams = []
        if plan.window is not None:
            plan.duration = plan.window
        plan.combat.notes.append(
            "绝影的10次斩击（声明击倒可追加）与斩击后强化分开保留参考；6秒仅为强化阶段参数，不证明完整技能持续或强化在开启时开始。"
        )
    else:
        hp = plan.combat.option("enemy_current_hp", 0)
        raw = max(hp * plan.bb["hp_ratio"], plan.attack * plan.bb["projectile_min_atk_scale"])
        plan.emit("天喟剑气", raw, dtype, 1)
        from rouge.engine.uncertain_sources import preserve_unplaced_sources

        plan.chen_phase_reference = {
            "kind": "swordwave",
            "declared_current_hp": hp,
            "hp_ratio_parameter": plan.bb["hp_ratio"],
            "minimum_attack_scale_parameter": plan.bb["projectile_min_atk_scale"],
            "body_duration_parameter_seconds": plan.combat.skill["duration"],
            "actual_collision_times_seconds": None,
            "collision_clock_verified": False,
            **preserve_unplaced_sources(
                [plan.components[-1]],
                window=plan.window,
                target_lifetime=plan.timeline.options.get("target_disappears_seconds"),
            ),
        }
        plan.regular(dtype, plan.bb["attack@atk_scale"], 3)
        plan.combat.notes.append(
            "剑气仅按声明当前生命与攻击力保底列单次条件参考；开启时释放不证明立即碰撞，独立剑气时钟不套用本体攻击或弹道时间。"
        )
    if plan.timeline.options.get("target_disappears_seconds") == 0 and plan.combat.n == 3:
        # The current target has no life even in continuous mode.
        for c in plan.components:
            c["hits"] = 0
            c["total"] = 0
            if "times_seconds" in c:
                c["times_seconds"] = []
        plan.timeline.streams = []
