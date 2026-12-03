def attack(plan):
    bottle = (
        plan.combat.talent("强击瓶专家", "power_attack_scale", 1)
        if plan.combat.s.get("power_coating", True) and not plan.normal
        else 1
    )
    if plan.normal:
        plan.regular(times=3)
    elif plan.combat.n == 1:
        plan.mode = "instant"
        plan.duration = 0 if plan.window is None else plan.window
        plan.emit("刚射", plan.attack * plan.bb["atk_scale_1"] * bottle, "physical", 4)
        if plan.combat.s.get("double_charge", True):
            plan.emit("刚连射", plan.attack * plan.bb["atk_scale_2"] * bottle, "physical", 5)
        plan.unbound_cast_reference = {
            "kind": "orchid_arrows",
            "parameter_rows": [
                ("首轮箭矢数量参数", 4, "支"),
                ("追加箭矢数量情景", 5 if plan.combat.s.get("double_charge", True) else 0, "支"),
                ("可充能次数参数", plan.combat.skill["max_charges"], "次"),
            ],
            "notes": ["四箭及可选五箭保留条件量；额外充能消费、发射/飞行、强击瓶逐箭覆盖和实际结束未绑定。"],
        }
    elif plan.combat.n == 2:
        plan.duration = plan.combat.skill["duration"] if plan.window is None else plan.window
        plan.emit("飞翔瞪射箭矢", plan.attack * plan.bb["attack@atk_scale_loop"] * bottle, "physical", 12)
        plan.emit("飞翔瞪射落地", plan.attack * plan.bb["attack@atk_scale_end"] * bottle, "physical", 1)
        plan.unbound_cast_reference = {
            "kind": "orchid_arrows",
            "parameter_rows": [
                ("三轮箭矢数量参数", 12, "支"),
                ("名义技能持续参数", plan.combat.skill["duration"], "秒"),
                ("起飞参数", plan.bb["attack@fly_duration"], "秒"),
                ("落地参数", plan.bb["attack@fly_end_duration"], "秒"),
            ],
            "notes": ["三轮3/4/5箭和落地只列条件来源；4.2秒与起落参数不证明各箭、落地或结束的实际相位。"],
        }
    else:
        plan.mode = "instant"
        plan.duration = 0 if plan.window is None else plan.window
        count = plan.combat.option("dragon_arrow_hits", 1, maximum=1000, integer=True)
        plan.emit("龙之箭物理", plan.attack * plan.bb["atk_scale"] * bottle, "physical", count)
        plan.emit("龙之箭法术", plan.attack * plan.bb["atk_scale_magic"] * bottle, "magic", count)
        plan.unbound_cast_reference = {
            "kind": "orchid_arrows",
            "parameter_rows": [
                ("描述蓄力时长参数", 3, "秒"),
                ("原表等待参数", plan.bb["wait_duration"], "秒"),
                ("声明龙之箭命中次数", count, "次"),
            ],
            "notes": [
                "先蓄力后射箭有描述依据；3秒与wait_duration参数不证明当前观察时钟上的释放/命中或整箭结束。",
                "贯穿路径和距离参数不转换为时间，不把指定次数放在开启或3秒时刻。",
            ],
        }
    plan.combat.notes.append(
        "强击瓶按本次命中仍在首次50次加成覆盖内估算；龙之箭次数取决于敌人体积与路径，使用指定命中次数。"
    )


def apply_talents(self):
    self.orchid_redeploy_delta = 0
    if "翔虫机动" in self.tv:
        # Reviewed original index3/prefab3 and its same-identity
        # TALENT_DATA_ONLY overrides retain a redeploy parameter.
        self.orchid_redeploy_delta = next(
            (t["values"]["respawn_time"] for t in self.talents if "respawn_time" in t["values"]), -15
        )
        self.redeploy = max(0, self.redeploy + self.orchid_redeploy_delta)
        if self.s.get("near_previous_deployment"):
            self.atk_bonus += self.talent("翔虫机动", "atk")


def attach_training(self, result, view):
    if self.s["operator"] == "char_1048_orchd2":
        module = next((m for m in self.p["modules"] if m["id"] == self.s.get("module_id")), None)
        elite = self.s.get("elite", 2)
        level = self.s.get("level") or self.p["phases"][elite]["max_level"]
        applied = bool(module and elite >= module["unlock_elite"] and level >= module["unlock_level"])
        module_delta = (
            module["levels"][self.s["module_level"] - 1]["attributes"].get("respawn_time", 0)
            if applied
            else 0
        )
        result["orchid_redeploy_reference"] = {
            "scope": "cultivated attribute and same-identity talent parameter reference",
            "operator_id": self.p["id"],
            "module_id": self.s.get("module_id"),
            "module_level": self.s.get("module_level", 0),
            "module_unlocked": applied,
            "module_attribute_delta_seconds_parameter": module_delta,
            "after_attribute_sources_seconds_reference": self.a["redeploy_seconds"],
            "talent_delta_seconds_parameter": self.orchid_redeploy_delta,
            "parameter_seconds": self.redeploy,
            "original_talent_identity": {"talent_index": 3, "prefab_key": "3"},
            "actual_retreat_seconds": None,
            "actual_defeat_seconds": None,
            "actual_next_deployment_seconds": None,
            "events_scheduled": False,
            "native_attachment_verified": False,
            "live_state_verified": False,
            "source_commit": "a550f5e048bb94e7cdefc6eb97a4091f0c4c7add",
            "source_selectors": [
                "character_table.char_1048_orchd2.phases[*].attributesKeyFrames[*].data.respawnTime",
                "character_table.char_1048_orchd2.potentialRanks[1].buff.attributes.attributeModifiers",
                "character_table.char_1048_orchd2.talents[1].candidates",
                "character_table.char_1048_orchd2.talents[3].candidates",
                "uniequip_table.equipDict.uniequip_002_orchd2",
                "battle_equip_table.uniequip_002_orchd2.phases[*].attributeBlackboard",
                "battle_equip_table.uniequip_002_orchd2.phases[*].parts[*].addOrOverrideTalentDataBundle.candidates",
            ],
        }
        result["estimate"]["notes"].append(
            "梓兰再部署为原始培养与同身份天赋的参数参考；实际撤退、倒下和再次部署的时刻及当前热更新未核验，未安排部署事件。"
        )
