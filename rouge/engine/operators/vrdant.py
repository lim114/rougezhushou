def attack(plan):
    if not plan.normal and plan.combat.n == 1:
        plan.mode = "passive"
        plan.duration = plan.window if plan.window is not None else 30
    plan.regular("magic" if not plan.normal and plan.combat.n == 2 else "physical")
    plan.combat.notes.append("维荻按本体在场计算；切换替身时技能中止，替身生命回复不计直接治疗。")


def apply_talents(self):
    if self.n == 1:
        self.hp_bonus += self.bb["max_hp"]
        self.res_bonus += self.bb["magic_resistance"]
