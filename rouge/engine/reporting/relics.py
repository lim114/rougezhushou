from rouge.core.formatting import metric, section
from rouge.data_ref.catalog import catalog

from .context import mechanism_sections


def relic_protection_section(protection, unit=None):
    if not protection:
        return None
    rows = []
    notes = []
    for p in protection:
        if p["kind"] == "barrier_on_deploy_ratio":
            rows.append(
                metric(
                    "barrier_" + p["relic_id"], p["name"] + " · 单次部署屏障参考", p["value"], "伤害吸收量"
                )
            )
        elif p["kind"] == "evasion_chance":
            label = {"physical": "物理闪避", "magic": "法术闪避"}[p["damage_type"]]
            rows.append(
                metric(
                    "evasion_" + p["relic_id"] + "_" + p["damage_type"],
                    p["name"] + " · " + label,
                    p["value"] * 100,
                    "%",
                )
            )
        elif p["kind"] == "shield_layers":
            rows.append(metric("shield_" + p["relic_id"], p["name"] + " · 部署初始护盾", p["value"], "层"))
    if any(p["kind"] == "barrier_on_deploy_ratio" for p in protection):
        notes.extend(
            [
                "按当前常态最大生命推导单个来源的部署屏障容量；未自动读取部署瞬间生命快照。",
                "不同屏障来源分别展示，不推定叠加、覆盖率或实际承伤总量；屏障不计入治疗HPS。",
            ]
        )
    if any(p["kind"] == "evasion_chance" for p in protection):
        notes.append(
            "逐来源、逐伤害类型展示闪避概率；未合成为技能/天赋/藏品综合闪避，也不将概率折算为实际减伤。真实伤害不套用这三件藏品。"
        )
    if any(p["kind"] == "shield_layers" for p in protection):
        notes.append(
            "护盾按层抵挡符合规则的伤害事件，不等于百分比生命屏障，也不能把一层当作一次完整多段攻击；此处为部署初始层数。"
        )
    return section(
        "relic_protection" + ("_" + unit["id"] if unit else ""),
        (unit["name"] + " · " if unit else "") + "藏品防护",
        rows,
        notes,
    )


def add_skill_effects(op, number, bb, sections, scenario, result, source, p):
    if op == "silverash" and number in (1, 2):
        discount = bb["svash2_s_1[deck].cost"] if number == 1 else bb["cost"]
        sections.append(
            section(
                "deployment_cost",
                "部署费用调整",
                [metric("ally_discount", "指定待部署干员减费上限", discount, "费")],
                ["减少另一名干员部署费用，不直接增加当前费用；实际节省取决于被选中的干员及其费用下限。"],
            )
        )
    if op == "char_4228_closur" and number == 2:
        sections.append(
            section(
                "deployment_cost",
                "部署费用调整",
                [
                    metric("rebate_ratio", "有效部署返费比例", bb["cost_return"] * 100, "%"),
                    metric("actual_rebate", "实际额外返费", None, "费"),
                ],
                [
                    "仅技能期间战术点效果范围内的有效部署生效；需要本局部署事件及其实际费用，不默认额外收益。部署返费与技能固定回费分别核算。"
                ],
            )
        )
    if op == "char_151_myrtle":
        sections.append(
            section(
                "flag",
                "执旗手机制",
                [metric("skill_block", "技能期间阻挡数", 0)],
                ["技能期间停止攻击；二技能另有治疗。" if number == 2 else "技能期间停止攻击。"],
            )
        )
    sections.extend(mechanism_sections(scenario, result, source, p))
    if result.get("relic_regeneration_rate") or result.get("known_relic_regeneration_rate"):
        sections.append(
            section(
                "relic_regeneration",
                "藏品生命回复",
                [metric("rate", "本体藏品生命回复速度", result["relic_regeneration_rate"], "生命/秒")],
                ["潜在生命回复，未扣满血造成的无效回复；不合并为直接治疗 HPS。"],
            )
        )
        if "known_relic_regeneration_rate" in result:
            sections[-1]["metrics"].append(
                metric(
                    "known_rate",
                    "未计待核倍率的回复速度小计",
                    result["known_relic_regeneration_rate"],
                    "生命/秒",
                )
            )


def add_deployment(result, sections):
    features = result.get("relic_features", [])
    refill = [r for r in result.get("relic_resolution", {}).get("rules", []) if r["kind"] == "ammo_refill"]
    if refill:
        rows = []
        notes = []
        for r in refill:
            a = r["ammo_parameters"]
            name = next(v["name"] for v in result["relic_resolution"]["records"] if v["id"] == r["relic_id"])
            rows.extend(
                [
                    metric("ammo_max_" + r["relic_id"], name + " · 当前已建模最大弹药", a["maximum"], "发"),
                    metric(
                        "ammo_threshold_" + r["relic_id"],
                        name + " · 正剩余弹药触发阈值",
                        a["threshold"],
                        "发",
                    ),
                    metric("ammo_refill_" + r["relic_id"], name + " · 单次补充额度", a["refill_count"], "发"),
                ]
            )
            if not a["can_trigger_before_empty"]:
                notes.append("阈值为0且要求剩余弹药大于0：本技能不能触发补弹，不增加总伤或持续时间。")
            if r.get("ammo_polling_pending"):
                notes.append("耗尽前检查窗口不足，完整技能输出和周期未知；补充额度不是实际已补回数量。")
            if a.get("partial_packet_reference"):
                counts = result["estimate"]["skill"].get("hit_counts", {})
                unresolved = (
                    result["relic_resolution"].get("ammo_refill_unresolved")
                    or r.get("ammo_polling_pending")
                    or r.get("ammo_order_pending")
                )
                rows.extend(
                    [
                        metric(
                            "ammo_full_cast_hits",
                            "单次技能预测攻击命中",
                            None if unresolved else counts.get("技能攻击"),
                            "次",
                        ),
                        metric(
                            "ammo_full_cast_recoveries",
                            "单次技能预测天赋回复次数",
                            None if unresolved else counts.get("火力电台本体生命回复"),
                            "次",
                        ),
                    ]
                )
                notes.extend(
                    [
                        "当前技能不足5发的最后一包仍完成五连击，天赋按5次消耗处理；不按余弹比例裁减。",
                        "次数为完整技能参考，不表示观察窗口内已经完成；轮询未确认时次数也保持未知。",
                        "末包机制资料：" + a["partial_packet_reference"]["source_url"],
                    ]
                )
            notes.extend(
                [
                    "先作单精度浮点乘法，再将阈值向下取整、补充量向上取整；10发的30%为3发，50发的30%为16发。",
                    "0.1秒检查相位/同帧回调未实机校准；此处为普通耗弹局外参考，每次开启至多一次。",
                    "来源：" + a["template_url"],
                    "原生算术证明：" + a["native_parameter_proof_sha256"],
                ]
            )
        reference = result.get("ammo_refill_reference", {})
        if len(reference.get("cases", [])) > 1:
            notes.append(
                "两本书共享同一弹药计数器的恢复额度；两种合法处理顺序均已核算。当前确定次数不表示触发时刻或获取先后已读取。"
            )
        sections.append(section("ammo_refill_reference", "藏品补弹参考", rows, notes))
    protection = relic_protection_section(result.get("relic_protection", []))
    if protection:
        sections.append(protection)
    deployment = result.get("deployment_reference", {})
    finite_speed = result.get("deployment_buff_reference")
    if finite_speed:
        sections.append(
            section(
                "deployment_attack_speed",
                "部署限时攻速",
                [
                    metric(
                        "snapshot_age", "当前属性参考时刻", finite_speed["snapshot_age_seconds"], "部署后秒"
                    ),
                    metric(
                        "permanent_speed",
                        "限时结束后的攻速",
                        finite_speed["permanent_attack_speed"],
                        "游戏数值单位",
                    ),
                    *[
                        metric(
                            "speed_" + s["id"],
                            catalog()["relics"][s["id"]]["name"] + " · 前10秒额外攻速",
                            s["attack_speed_addition"],
                            "游戏数值单位",
                        )
                        for s in finite_speed["spans"]
                    ],
                ],
                [
                    "两种疗养卡可同时生效；每次部署重新获得10秒，技能开启不会刷新。",
                    "初动、单次技能和本轮周期按同一部署时钟计算；到期时攻击前后摇的中途变速仍采用明确的开始帧参考。",
                ],
            )
        )
    if any(
        r["kind"] == "deployment_cost_add" and not r.get("token_only") for r in features
    ) and not deployment.get("cost"):
        sections.append(
            section(
                "relic_deployment",
                "藏品部署费用",
                [metric("cost", "本体首次部署费用参考", result["deployment_cost"], "费")],
                ["来自培养档案与藏品的部署费用加减；未包含重复部署涨费、环境限制和费用返还。"],
            )
        )
    cost = deployment.get("cost")
    if cost:
        notes = [
            "培养费用与符文先计算并作半值取偶；重部署倍率与卡片倍率分别向下取整，最后加减费用并限制至0–99。",
            "显示首次部署的局外预计值；未观测本局实际扣费、部署次数或外部技能减费。",
        ]
        if cost["excluded_script_discounts"] or cost["missing_conditions"]:
            notes.append("存在脚本减费或缺失费用条件：显示的单项符文参考未计入这些部分，复合费用保持未知。")
        sections.append(
            section(
                "relic_deployment_reference",
                "藏品部署费用参考",
                [
                    metric("cultivation_cost", "培养档案费用", cost["cultivation_cost"], "费"),
                    metric("rune_addition", "已确认藏品符文加减", cost["rune_addition"], "费"),
                    metric("rune_factor", "藏品符文费用倍率", cost["rune_factor"]),
                    metric("rune_reference", "符文取整后费用", cost.get("attributes_cost"), "费"),
                    metric("combined_reference", "首次部署预计费用", cost["combined_reference"], "费"),
                ],
                notes,
            )
        )
    first = deployment.get("first_deployment_cost")
    if first:
        notes = [
            "先完成符文费用取整，再乘首次卡片倍率并向下取整；已确认的他缚与铁卫可以组合。",
            "卡片在本次成功部署扣费后消耗。本工具只估算首次部署，未观测本局是否已经消耗。",
        ]
        if first["excluded_discount_sources"]:
            notes.append("同时存在其他费用来源或未确认条件：复合费用保持未知，不假定折扣的先后次序。")
        sections.append(
            section(
                "first_deployment_reference",
                "首次部署费用参考",
                [
                    metric("cultivation_cost", "培养档案费用", first["cultivation_cost"], "费"),
                    metric("card_factor", "首次部署卡片倍率", first["card_factor"]),
                    metric("combined_reference", "首次部署预计费用", first["combined_reference"], "费"),
                ],
                notes,
            )
        )
    for loss in deployment.get("hp_loss", []):
        notes = [
            "使用本体常态最大生命与明确给出的本次事件前生命比例；不改生命上限，不扣屏障。",
            "本次部署未触发时仅计算一次当前生命损失；已触发标记下本次额外损失为0。重算不推进状态，退场后新部署需新的明确情景。",
            "局外独立理论值；不自动读取当前生命或真实触发帧，不将事件后的生命比例自动套给低血量增益，不混入技能伤害/HPS。",
        ]
        if loss["loss_unused"] is not None:
            notes.append(
                "本次部署触发状态：" + ("尚未损血" if loss["loss_unused"] else "已经损血，不重复扣除")
            )
        sections.append(
            section(
                "relic_deployment_loss",
                "他缚 · 部署损血参考",
                [
                    metric("max_hp", "常态最大生命参考", loss["max_hp_reference"]),
                    metric("before", "本次事件前当前生命参考", loss["hp_before_loss"]),
                    metric("ratio", "单次当前生命损失比例", loss["loss_ratio"] * 100, "%"),
                    metric("lost", "本次额外生命损失", loss["lost_hp"]),
                    metric("after", "本次事件后当前生命参考", loss["hp_after_loss"]),
                ],
                notes,
            )
        )
    if any(r["kind"] == "token_deploy_slot_free" for r in features):
        sections.append(
            section(
                "relic_tokens",
                "藏品召唤物规则",
                notes=["符合召唤物选择器的单位不占部署人数；不扩大召唤物自身在场数量上限。"],
            )
        )
    return features


def add_tokens_and_control(result, sections, scenario, features):
    for token in result.get("relic_token_stats", []):
        protection = relic_protection_section(token.get("protection", []), token)
        if protection:
            sections.append(protection)
        sources = "及".join(token.get("modifier_sources", ["藏品"]))
        module = token.get("module_reference")
        cost_module = token.get("module_cost_reference")
        notes = [
            "使用独立召唤物档案与适用的"
            + sources
            + "；不继承召唤师信赖或职业加成，"
            + (
                "已覆盖深海色SUM-Y的费用、持有/在场上限及生命叠加；未覆盖其他召唤物模组。"
                if module
                else "已覆盖望TRP-X的棋子固定费用修正；额外部署数、特殊天赋与实际在场数量仍未核验。"
                if cost_module
                else "未覆盖召唤物模组与特殊天赋修正。"
            )
        ]
        sections.append(
            section(
                "relic_token_" + token["id"],
                token["name"] + " · " + sources + "属性参考",
                [
                    metric("hp", "生命", token["hp"]),
                    metric("attack", "攻击", token["attack"]),
                    metric("defense", "防御", token["defense"]),
                    metric("speed", "攻速", token["attack_speed"], "游戏数值单位"),
                    metric("cost", "部署费用", token["deployment_cost"], "费"),
                ],
                notes,
            )
        )
        if module:
            sections[-1]["metrics"].extend(
                [
                    metric("module_stage", "装备模组阶段", module["module_level"], "级"),
                    metric("held_limit", "触手持有上限", module["held_limit"], "个"),
                    metric("concurrent_limit", "触手同时在场上限", module["concurrent_limit"], "个"),
                    metric(
                        "model_count", "参与测算触手数（局外假设）", scenario.get("summon_count", 1), "个"
                    ),
                    metric("module_hp_pct", "模组单项生命提升", module["hp_pct"] * 100, "%"),
                ]
            )
            sections[-1]["notes"].append(
                "同时在场上限来自触手自己的数量限制；所选数量仍受关卡可用部署位、地块和当前库存约束。持有上限不会自动作为在场数量，不推断真实站位或数量。"
            )
            if module["hp_composition_verified"] and module["hp_pct"]:
                sections[-1]["notes"].append(
                    "生命先计入适用的藏品和分队加成并取整，再计入模组天赋；模组与其他普通生命百分比加成相加。百分比生命回复使用此处的预计生命。"
                )
            if module["hp_composition_pending"]:
                sections[-1]["metrics"].extend(
                    [
                        metric("module_only_hp", "仅模组的生命参考", module["module_only_hp"]),
                        metric(
                            "other_sources_only_hp",
                            "不含模组的其他来源生命参考",
                            module["other_sources_only_hp"],
                        ),
                    ]
                )
                sections[-1]["notes"].append(
                    "模组与藏品/分队生命的叠加层尚未核验：复合生命及依赖该生命的回复未知；上述两个单项不可自行相加或相乘。已确认伤害与固定生命回复不受影响。"
                )
        if cost_module:
            sections[-1]["metrics"].extend(
                [
                    metric("module_stage", "装备模组阶段", cost_module["module_level"], "级"),
                    metric("module_cost_add", "模组棋子费用修正", cost_module["cost_add"], "费"),
                ]
            )
            sections[-1]["notes"].append(
                "仅修正已解锁模组对应棋子的培养费用参考；不扩大棋子数量、不推断库存、地块或真实部署。"
            )
        if "regeneration_rate" in token:
            sections[-1]["metrics"].append(
                metric("regeneration_rate", "藏品常态生命回复", token["regeneration_rate"], "生命/秒")
            )
            if "known_regeneration_rate" in token:
                sections[-1]["metrics"].append(
                    metric(
                        "known_regeneration_rate",
                        "未计待核倍率的回复速度小计",
                        token["known_regeneration_rate"],
                        "生命/秒",
                    )
                )
    incoming = [r for r in features if r["kind"] == "incoming_element_resistance"]
    if incoming:
        sections.append(
            section(
                "relic_element_resistance",
                "藏品元素防护",
                [metric("resistance", "受到的元素损伤减免", incoming[0]["value"] * 100, "%")],
                ["影响我方受到的元素损伤积累，不减敌方元素生命伤害；实际承受总量尚未模拟。"],
            )
        )
    control = [r for r in features if r["kind"] == "status_duration_delta"]
    if control and any(s["id"] == "control" for s in sections):
        sections.append(
            section(
                "relic_control",
                "藏品状态时长参考",
                [metric("factor", "敌人状态时长调整系数", 1 + control[0]["value"])],
                ["仅报告黑板的状态时长调整；免疫、基础抗性和具体控制命中时序仍需核对。"],
            )
        )
