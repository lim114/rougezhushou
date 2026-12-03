def attack(plan):
    if not plan.normal and plan.combat.s["operator"] == "char_1029_yato2":
        plan.attack += plan.combat.base * plan.combat.talent("鬼人强化状态", "atk")
    arts = plan.combat.talent("双雷剑麒麟", "attack@atk_scale_1")
    if plan.normal:
        count = plan.attacks()
        plan.emit("普通斩击", plan.attack, "physical", count)
        plan.emit("双雷剑麒麟", plan.attack * arts, "magic", count)
    elif plan.combat.n == 1:
        attack_count = plan.attacks()
        # Third attack changes to six hits; the other two attacks have two hits.
        count = (attack_count // 3) * 10 + (attack_count % 3) * 2
        plan.emit("鬼人化", plan.attack, "physical", count)
        plan.emit("双雷剑麒麟", plan.attack * arts, "magic", count)
        plan.mode = "deployment"
    elif plan.combat.n == 2:
        plan.mode = "deployment"
        plan.duration = 0 if plan.window is None else plan.window
        plan.emit("乱舞", plan.attack * plan.bb["atk_scale"], "physical", 16)
        plan.emit("强化双雷剑麒麟", plan.attack * arts * plan.bb["talent_scale"], "magic", 16)
        plan.unbound_cast_reference = {
            "kind": "yato_deployment",
            "parameter_rows": [
                ("斩击数量参数", 16, "次"),
                ("物理斩击倍率参数", plan.bb["atk_scale"], "倍"),
                ("第一天赋运算倍率参数", plan.bb["talent_scale"], "倍"),
            ],
            "notes": [
                "16次斩击与第一天赋保留逐段条件伤害；首伤、段间隔、碰撞与实际结束未绑定。",
                "部署触发不证明0秒完成；不按攻击速度均分斩击，也不推导技能结束后天赋的绝对起点。",
            ],
        }
    else:
        plan.mode = "deployment"
        plan.duration = 0 if plan.window is None else plan.window
        count = plan.combat.option("dash_hits", 1, maximum=100, integer=True)
        plan.emit("空中回旋乱舞", plan.attack * plan.bb["atk_scale"], "physical", count)
        plan.emit("双雷剑麒麟", plan.attack * arts * plan.bb["atk_scale"], "magic", count)
        plan.unbound_cast_reference = {
            "kind": "yato_deployment",
            "parameter_rows": [
                ("声明回旋命中次数", count, "次"),
                ("斩击倍率参数", plan.bb["atk_scale"], "倍"),
                ("基础突进距离参数", plan.bb["min_dist"], "格"),
                ("最大突进距离参数", plan.bb["max_dist"], "格"),
            ],
            "notes": [
                "突进斩击与第一天赋保留指定次数的条件伤害；实际速度、路径碰撞和结束未绑定。",
                "距离参数不转换为时间，指定命中次数不证明开启即命中；本体供靶范围不证明独立突进路径覆盖。",
            ],
        }
        plan.combat.notes.append(
            "回旋命中次数由敌人体积、碰撞、路径决定，不能按攻击速度推算；当前使用明确指定命中次数。"
        )
