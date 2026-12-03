from rouge.engine.timing import phase_totals


def attack(plan):
    if not plan.normal:
        if plan.combat.n == 1:
            plan.mode = "instant"
            plan.duration = 0 if plan.window is None else plan.window
            plan.instant("magic", plan.bb["atk_scale"])
        elif plan.combat.n == 2:
            plan.mode = "infinite"
            plan.duration = plan.window if plan.window is not None else 30
            plan.regular("magic", plan.bb["attack@atk_scale_s2"])
            coverage = plan.combat.option("snow_coverage", 1, maximum=1)
            plan.emit("积雪持续伤害", plan.attack * plan.bb["talent@s2_magic_scale"], "magic", 0)
            if (
                plan.duration > 0
                and coverage > 0
                and plan.timeline.options.get("target_disappears_seconds") != 0
            ):
                plan.components[-1]["actual_total"] = None
            plan.components[-1]["timing_reference"] = "snow field coverage and first tick unverified"
        else:
            plan.regular(
                "magic",
                plan.bb["attack@atk_scale_s3"],
                resistance=max(0, plan.combat.enemy_res - plan.bb["magic_resist_penetrate_fixed"]),
            )
    # A declared observation count has no sourced stage/phase identity.
    # Never replay it as another count during the recharge plan.
    entries = 0 if plan.normal else plan.combat.option("snow_entries", 0, maximum=1000, integer=True)
    plan.emit(
        "积雪经过伤害", plan.attack * plan.combat.talent("无垠的雪景", "talent_magic_scale"), "magic", entries
    )
    if entries > 0:
        from rouge.engine.uncertain_sources import preserve_unplaced_sources

        reference = preserve_unplaced_sources(
            [plan.components[-1]],
            window=plan.window,
            target_lifetime=plan.timeline.options.get("target_disappears_seconds"),
        )
        plan.external_event_reference = {
            **reference,
            "kind": "snow_entries",
            "parameter_rows": [
                ("声明观察窗口内积雪经过次数", entries, "次"),
                ("当前阶段攻击力条件参考", plan.attack, "攻击"),
                ("经过伤害倍率参数", plan.combat.talent("无垠的雪景", "talent_magic_scale"), "倍"),
            ],
            "notes": [
                "经过计数只声明观察窗口内条件来源；实际进入时刻、施放前后归属和经过时攻击快照未知。",
                "不向充能期复制声明次数；本体攻击范围不证明积雪场地覆盖，当前阶段攻击仅作条件参考。",
            ],
        }
    if plan.window == 0 or plan.timeline.options.get("target_disappears_seconds") == 0:
        for c in plan.components:
            c["hits"] = 0
            c["total"] = 0
            if "times_seconds" in c:
                c["times_seconds"] = []
            c.pop("instant_event", None)
    plan.combat.notes.append(
        "阵法术师充能期不进行普通攻击；积雪经过次数与覆盖比例分别指定，不把减速或冻结当伤害。"
    )


def apply_talents(self):
    self.def_bonus += 2
    self.res_bonus += 20


def attach_field(self, result, view):
    if self.s["operator"] == "char_1046_sbell2" and self.n == 2:
        snow = next(c for c in view.full["components"] if c["name"] == "积雪持续伤害")
        result["snow_field_reference"] = {
            "per_tick_damage_reference": snow["per_hit"],
            "tick_interval_parameter_seconds": 1,
            "declared_coverage_fraction": self.option("snow_coverage", 1, maximum=1),
            "target_condition_reference": "处于积雪上的地面敌人",
            "actual_coverage_windows_seconds": None,
            "actual_tick_times_seconds": None,
            "source_possible": {
                "cast": "actual_total" in snow,
                "window": any(
                    c["name"] == "积雪持续伤害" and "actual_total" in c for c in view.shown["components"]
                ),
            },
            "skill_duration_kind": "infinite",
            "post_skill_snow_lifecycle_verified": False,
        }
        from rouge.engine.uncertain_sources import mask_pending_damage

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["complete"] = False
        result["estimate"]["complete"] = False
        self.notes.append(
            "积雪覆盖比例不证明首跳、实际覆盖区间或技能后雪的生命周期；仅列每秒条件参数，不生成实际跳数。"
        )
    if self.s["operator"] == "char_1046_sbell2" and self.n == 1:
        # Retain the old zero-duration arithmetic as a parameter reference,
        # not proof of skill end/SP lockout or a complete repeating cycle.
        known = [c for c in view.full["components"] if "actual_total" not in c]
        body_cycle = (
            phase_totals(known, view.output.cycle)[0]
            + (view.output.normal["damage"] if view.output.normal else 0)
            if view.output.cycle is not None
            else None
        )
        skill = result["estimate"]["skill"]
        result["sbell_instant_reference"] = {
            "per_hit_damage_reference": next(
                c["per_hit"] for c in view.full["components"] if c["name"] == "施放伤害"
            ),
            "attack_scale_parameter": self.bb["atk_scale"],
            "charge_count_parameter": view.clock.sp["max_charges"],
            "parameter_clock_reference": {
                **{
                    k: skill[k]
                    for k in ("initial_seconds", "duration_seconds", "recharge_seconds", "cycle_seconds")
                },
                "cycle_damage": body_cycle,
                "cycle_dps": body_cycle / view.output.cycle if view.output.cycle else None,
            },
            "actual_skill_end_seconds": None,
            "skill_lifecycle_binding_verified": False,
            "observation_seconds": view.shown["duration"],
        }
        for key in (
            "duration_seconds",
            "recharge_seconds",
            "cycle_seconds",
            "phase_damage",
            "phase_healing",
            "cycle_damage",
            "cycle_healing",
            "cycle_dps",
            "cycle_hps",
        ):
            skill[key] = None
        if "known_damage_subtotals" in result:
            for key in ("phase_damage", "cycle_damage", "cycle_dps"):
                result["known_damage_subtotals"][key] = None
        result["timing"]["phase_clock_unbound"] = True
        result["complete"] = False
        result["estimate"]["complete"] = False
        result["estimate"]["notes"].append(
            "铃音吹雪原描述的立即伤害保留参数来源参考；原有0秒结束/回转算术另存参数参考，不证明实际技能结束、阻回和多充能链。观察窗口保留指定长度，零窗口没有伤害。"
        )
