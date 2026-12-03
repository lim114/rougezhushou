def attack(plan):
    if not plan.normal and plan.combat.n == 1:
        plan.attack = plan.combat.base_attack
    if plan.combat.s.get("reinforcement_blocks_target"):
        plan.attack *= 1.5
    plan.regular(scale=plan.bb.get("attack@atk_scale", 1))
    plan.combat.notes.append(
        "仅计可露希尔自身输出；指挥中心攻击为0，援军的独立攻击不相加。援军阻挡目标时才计150%特性。"
    )
