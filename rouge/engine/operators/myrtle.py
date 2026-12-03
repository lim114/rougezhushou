import math


def attack(plan):
    if plan.normal:
        plan.regular(name="普攻")
    elif plan.combat.n == 2:
        plan.emit(
            "治愈之翼",
            plan.attack * plan.bb["attack@heal_scale"],
            "healing",
            math.floor(plan.duration) * min(1, plan.healing_targets),
        )
        plan.combat.notes.append(
            "治愈之翼每秒至多治疗一名友方，零受疗目标不产生治疗；敌方供靶区间不代替友方受疗条件。"
        )
