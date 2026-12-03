from rouge.engine.attribute_limits import effective_attack_speed


def attack(plan):
    notes = plan.combat.option(
        "note_count", 0, maximum=plan.combat.talent("颂乐音符", "max_cnt", 10), integer=True
    )
    defense = plan.combat.enemy_def * (1 - notes * plan.combat.talent("颂乐音符", "def_penetrate_ratio"))
    resistance = plan.combat.enemy_res * (
        1 - notes * plan.combat.talent("颂乐音符", "magic_resist_penetrate_ratio")
    )
    ranged_scale = 0.8 if plan.combat.s.get("ranged_attack", True) else 1
    if (
        plan.combat.s.get("module_id")
        and not plan.normal
        and plan.combat.tv.get("颂乐音符", {}).get("max_cnt", 10) > 10
    ):
        ranged_scale = 1
    if plan.normal:
        plan.regular("physical", ranged_scale, defense=defense)
    elif plan.combat.n == 1:
        plan.mode = "instant"
        plan.duration = 0 if plan.window is None else plan.window
        scales = [plan.bb["atk_scale"]] + [plan.bb[f"atk_scale_{i}"] for i in range(2, 9)]
        for i, scale in enumerate(scales):
            plan.emit(
                f"新月音符{i + 1}", plan.attack * scale * ranged_scale, "magic", 1, resistance=resistance
            )
        plan.unbound_cast_reference = {
            "kind": "xiangzi_notes",
            "parameter_rows": [
                ("音符数量参数", 8, "个"),
                ("可充能次数参数", plan.combat.skill["max_charges"], "次"),
            ],
            "notes": ["八音符倍率是条件来源参考；首个音符、后续间隔、独立碰撞与实际结束未绑定。"],
        }
    elif plan.combat.n == 2:
        plan.mode = "switch"
        plan.duration = plan.window if plan.window is not None else 30
        organ = plan.combat.s.get("organ_mode", False)
        if organ:
            plan.speed_reference += plan.bb["attack@attack_speed"]
            plan.speed = effective_attack_speed(plan.speed_reference)
            plan.interval = plan.combat.a["interval"] * 100 / plan.speed
        else:
            plan.attack += plan.combat.base * plan.bb["attack@atk"]
        plan.regular(
            "magic" if organ else "physical",
            ranged_scale,
            2 if plan.combat.s.get("fever") else 1,
            defense=defense,
            resistance=resistance,
        )
    else:
        plan.regular(
            "physical", plan.bb["attack@atk_scale"] * ranged_scale, 2, name="钢琴音符", defense=defense
        )
        plan.regular(
            "magic", plan.bb["attack@atk_scale"] * ranged_scale, 2, name="风琴音符", resistance=resistance
        )
    plan.combat.notes.append(
        "祥子按指定音符数计算穿透，范围内持续供靶；Fever只改变有明确二连击描述的技能。音符飞行延迟和实际碰撞丢失未模拟。"
    )
