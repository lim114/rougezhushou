from rouge.engine.attribute_limits import effective_attack_speed


def attack(plan):
    plan.attack = plan.combat.base_attack
    own_events = plan.attack_times()
    plan.emit(
        "本体普攻",
        plan.attack if plan.normal else plan.combat.base_attack,
        "magic",
        len(own_events),
        event_times=own_events,
    )
    token, token_effects = plan.combat.token_reference("token_10001_deepcl_tentac")
    from rouge.engine.summons import token_concurrent_limit

    cap = token_concurrent_limit(plan.combat.p, plan.combat.s, "token_10001_deepcl_tentac")
    count = plan.combat.option(
        "summon_count",
        1,
        maximum=cap if cap is not None else plan.combat.talent("召唤触手", "cnt", 2),
        integer=True,
    )
    # Token stats are not the operator's stats, and receive no trust or potential ATK.
    raw = token["attack"] * (
        1
        + sum(e["value"] for e in token_effects if e["kind"] == "attack_pct")
        + (0 if plan.normal or plan.combat.n != 1 else plan.bb["atk"])
    )
    token_speed = effective_attack_speed(
        token["attack_speed"] + sum(e["value"] for e in token_effects if e["kind"] == "attack_speed")
    )
    token_stream = plan.timeline.attacks(
        plan.duration,
        token["interval"] * 100 / token_speed,
        token_speed,
        unit=next(iter(plan.combat.p["tokens"])),
    )
    token_events = (
        token_stream["emitted_times_seconds"]
        if plan.timeline.mode == "frames" and plan.window is None and not plan.normal
        else token_stream["times_seconds"]
    )
    hits = len(token_events) * count
    plan.emit(
        "触手",
        raw,
        "physical",
        hits,
        effects=token_effects,
        event_times=[t for t in token_events for _ in range(int(count))],
    )
    if not plan.normal and plan.combat.n == 1:
        scope = (
            f"名义技能持续参数 {plan.duration:g} 秒"
            if plan.window is None
            else f"观察窗口中 {plan.duration:g} 秒的名义技能覆盖假设"
        )
        plan.combat.notes.append(
            f"触手数量 {count:g}（局外假设）；{scope}下，按基础每只 {plan.bb['hp_recovery_per_sec']:g} 生命/秒连续覆盖的回复参考 {plan.bb['hp_recovery_per_sec'] * plan.duration * count:g}（未计生命回复效果倍率）；实际触手在场、技能回复覆盖及时钟未核验，实际回复总量未知，生命回复不计直接治疗。"
        )
    plan.combat.notes.append(
        "触手不继承本体信赖/潜能及职业加成；已确认的所有我方单位藏品攻击/攻速及敌方易伤单独套用。"
    )
