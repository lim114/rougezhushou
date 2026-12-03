import math
from functools import partial

from rouge.data_ref.catalog import (
    catalog,
    resolve_cultivation,
    talent_candidate_eligible,
)
from rouge.engine.attribute_limits import effective_attack_speed
from rouge.engine.enemy_environment import damage_factor
from rouge.engine.operators import STRATEGIES
from rouge.engine.relic_attributes import is_attribute_rune
from rouge.engine.relics import effective_skill


def selected_talents(profile, scenario):
    talents, parts, _ = _selected_talent_reference(profile, scenario)
    return talents, parts


def _selected_talent_reference(profile, scenario):
    """Share the selected equipment and cultivation with Combat's trait consumers."""
    elite, level = resolve_cultivation(profile, scenario)
    potential = scenario.get("potential", 1) - 1
    eligible = partial(talent_candidate_eligible, elite=elite, level=level, potential_rank=potential)
    talents = {}
    for i, candidates in enumerate(profile["talents"]):
        candidates = [t for t in candidates if eligible(t)]
        if candidates:
            talents[i] = candidates[-1]
    module = next((m for m in profile["modules"] if m["id"] == scenario.get("module_id")), None)
    parts = []
    equipped = None
    if module and elite >= module["unlock_elite"] and level >= module["unlock_level"]:
        equipped = module
        parts = module["levels"][scenario["module_level"] - 1]["parts"]
        from rouge.engine.gnosis_module_reference import selected_reference

        gnosis_reference = selected_reference(
            profile, module, scenario["module_level"], parts, talents.get(0), eligible
        )
        if gnosis_reference:
            talents[0] = {
                **talents[0],
                "reference_only": True,
                "reference_identity": {"talent_index": 0, "prefab_key": "1"},
                "gnosis_isw_a_reference": gnosis_reference,
            }
        for part in parts:
            if part.get("isToken"):
                continue
            candidates = (part.get("addOrOverrideTalentDataBundle") or {}).get("candidates") or []
            grouped = {}
            for candidate in candidates:
                index = candidate.get("talentIndex", -1)
                if index >= 0 and eligible(candidate):
                    grouped[index] = candidate
            for index, talent in grouped.items():
                if gnosis_reference and index == 0:
                    continue
                if (
                    profile["id"] == "char_437_mizuki"
                    and module["id"] == "uniequip_003_mizuki"
                    and part.get("target") == "TALENT"
                    and index == 0
                    and talent.get("prefabKey") == "10"
                    and talent.get("isHideTalent") is True
                    and talent.get("name") is None
                    and talents.get(index, {}).get("name") == "创伤性癔症"
                    and talents[index]["values"].get("attack@mizuki_t_1.atk_scale") == 0.5
                ):
                    # Pinned original prefab 1 remains a conditional reference.
                    # Prefab 10's attachment/retention CFG is not available;
                    # keep its distinct fields without merging talent values.
                    talents[index] = {
                        **talents[index],
                        "reference_only": True,
                        "reference_identity": {"talent_index": 0, "prefab_key": "1"},
                        "unresolved_module_ability": {
                            "target": part["target"],
                            "talent_index": index,
                            "prefab_key": talent["prefabKey"],
                            "res_key": part.get("resKey"),
                            "hidden": True,
                            "name": talent["name"],
                            "blackboard": {b["key"]: b["value"] for b in talent["blackboard"]},
                            "attachment_verified": False,
                        },
                    }
                    continue
                name = talent["name"]
                if (
                    profile["id"] == "char_437_mizuki"
                    and module["id"] == "uniequip_004_mizuki"
                    and part.get("target") == "TALENT_DATA_ONLY"
                    and index == 0
                    and name is None
                ):
                    # Reviewed IS data-only overlay targets the same existing
                    # talent; its null label must not erase that identity.
                    name = talents.get(index, {}).get("name")
                talents[index] = {
                    "name": name,
                    "description": talent.get("upgradeDescription"),
                    "values": {b["key"]: b["value"] for b in talent["blackboard"]},
                }
    return list(talents.values()), parts, (equipped, elite, level, scenario.get("module_level", 0))


class CombatAttributes:
    def __init__(self, scenario, attributes, profile):
        self.s = scenario
        self.p = profile
        self.a = attributes
        self.n = scenario["skill"]
        self.skill = self.p["skills"][self.n - 1]["levels"][scenario.get("skill_rank", 10) - 1]
        self.skill = effective_skill(self.skill, scenario)
        self.bb = self.skill["values"]
        self.talents, self.module_parts, cultivation = _selected_talent_reference(self.p, scenario)
        self.tv = {t["name"]: t["values"] for t in self.talents}
        from rouge.data_ref.susuro_healing import reference as susuro_healing_reference

        self.susuro_module_healing_reference = susuro_healing_reference(
            self.p, scenario, cultivation=cultivation
        )
        from rouge.data_ref.guardian_healing import (
            reference as guardian_healing_reference,
        )

        self.guardian_module_healing_reference = guardian_healing_reference(
            self.p, scenario, cultivation=cultivation
        )
        self.gnosis_isw_a_reference = next(
            (t["gnosis_isw_a_reference"] for t in self.talents if t.get("gnosis_isw_a_reference")), None
        )
        self.mizuki_amb_y_reference = next(
            (t for t in self.talents if t.get("unresolved_module_ability")), None
        )
        self.effects = list(scenario.get("effects", []))
        # Manual stat effects belong to the operator unless their unit scope is explicit.
        from copy import deepcopy

        self.token_effects = [
            deepcopy(e)
            for e in scenario.get("effects", [])
            if not e.get("_verified_rule")
            and (
                e.get("target_scope") == "all_units"
                or (e["kind"] == "damage_taken" and not e.get("profession") and not e.get("position"))
            )
        ]
        self.token_effects.extend(scenario.get("_token_relic_effects", []))
        self.warnings = []
        self.notes = []
        self.inapplicable = []
        for rid in scenario.get("relic_ids", []):
            relic = catalog()["relics"].get(rid)
            if not relic or not relic["supported"]:
                self.warnings.append((relic["name"] if relic else rid) + "：效果未覆盖。")
                continue
            applicable = [
                e
                for e in relic["effects"]
                if (not e.get("profession") or self.p["profession"] in e["profession"].split("|"))
                and (not e.get("position") or e["position"] == self.p["position"])
            ]
            self.effects.extend(applicable)
            self.token_effects.extend(
                e
                for e in relic["effects"]
                if not e.get("profession")
                and not e.get("position")
                and (e["kind"] == "damage_taken" or "我方单位" in relic["usage"])
            )
            if not applicable:
                self.inapplicable.append(rid)
        for effect in self.effects:
            if effect["kind"] not in (
                "attack_pct",
                "hp_pct",
                "defense_pct",
                "resistance_flat",
                "attack_speed",
                "sp_recovery",
                "damage_taken",
            ):
                raise ValueError("加成类型尚未支持。")
            self.value(
                abs(effect["value"])
                if effect.get("_verified_rule") and effect["kind"] in ("hp_pct", "attack_speed")
                else effect["value"],
                "藏品加成",
            )
        self.enemy_def = self.option("enemy_defense", 0)
        self.enemy_res = self.option("enemy_resistance", 0, maximum=100)
        for field in ("window_seconds", "skill_duration_seconds"):
            if field in scenario:
                scenario[field] = self.option(field, maximum=3600)
        self.base = float(scenario["base_attack"])
        self.value(self.base, "基础攻击")
        self.atk_bonus = self.total("attack_pct")
        self.as_bonus = self.total("attack_speed")
        self.hp_bonus = self.total("hp_pct")
        self.def_bonus = self.total("defense_pct")
        self.res_bonus = self.total("resistance_flat")
        self.initial_bonus = 0
        self.sp_extra = 0
        self.shu_periodic_sp_reference = None
        self.redeploy = attributes["redeploy_seconds"]
        self.atk_flat = 0
        self.strategy = STRATEGIES.get(scenario["operator"])
        self.apply_self_talents()
        self.base_attack = self.base * (1 + self.atk_bonus) + self.atk_flat
        self.base_speed_reference = attributes["attack_speed"] + self.as_bonus
        self.base_speed = effective_attack_speed(self.base_speed_reference)
        self.normal_interval = attributes["interval"] * 100 / self.base_speed
        self.stats = {
            "hp": attributes["hp"] * (1 + self.hp_bonus),
            "attack": self.base_attack,
            "defense": attributes["defense"] * (1 + self.def_bonus),
            "resistance": min(100, attributes["resistance"] + self.res_bonus),
            "redeploy_seconds": self.redeploy,
            "attack_speed": self.base_speed,
            "attack_speed_reference": self.base_speed_reference,
            "block_count": attributes["block_count"],
        }
        from rouge.engine.panel_native_bridge import normal_terms

        self.native_normal_terms = normal_terms(
            attributes,
            self.base,
            hp_multiplier=self.hp_bonus,
            attack_multiplier=self.atk_bonus,
            attack_flat=self.atk_flat,
            defense_multiplier=self.def_bonus,
            resistance_addition=self.res_bonus,
            attack_speed_addition=self.as_bonus,
        )

    @staticmethod
    def value(value, label, maximum=None, integer=False):
        value = float(value)
        if (
            not math.isfinite(value)
            or value < 0
            or (maximum is not None and value > maximum)
            or (integer and not value.is_integer())
        ):
            raise ValueError(label + "需要范围内的有限非负" + ("整数。" if integer else "数。"))
        return value

    def option(self, key, default=0, maximum=None, integer=False):
        value = self.s.get(key, default)
        # Healing-target validation uses the public capability gate; inactive fields stay ignored.
        if key != "healing_targets" and isinstance(value, bool):
            raise ValueError(key + "需要范围内的有限非负" + ("整数。" if integer else "数。"))
        return self.value(value, key, maximum, integer)

    def total(self, kind):
        return sum(float(e["value"]) for e in self.effects if e["kind"] == kind)

    def talent(self, name, key, default=0):
        return self.tv.get(name, {}).get(key, default)

    def token_reference(self, token_id):
        from rouge.engine.summons import token_attributes

        runes = []
        ordinary = []
        for effect in self.token_effects:
            rune = is_attribute_rune(effect)
            if not effect.get("token_ids") or token_id in effect["token_ids"]:
                (runes if rune else ordinary).append(effect)
        runes += [
            e
            for e in self.s.get("_attribute_runes", [])
            if e.get("origin") == "run_squad" and e.get("target_scope") == "all_units"
        ]
        hp_pct = sum(e["value"] for e in ordinary if e["kind"] == "hp_pct")
        return token_attributes(self.p, self.s, token_id, hp_pct, rune_effects=runes), ordinary

    def apply_self_talents(self):
        strategy = self.strategy
        if strategy and strategy.stat_talent:
            name = strategy.stat_talent
            self.atk_bonus += self.talent(name, "atk")
            self.as_bonus += self.talent(name, "attack_speed")
            self.def_bonus += self.talent(name, "def")
        if strategy and strategy.talents:
            strategy.talents(self)

    def hit(self, raw, dtype, defense=None, resistance=None, effects=None):
        defense = self.enemy_def if defense is None else max(0, defense)
        resistance = self.enemy_res if resistance is None else max(0, resistance)
        if effects is None:
            penetration = sum(
                r["value"] for r in self.s.get("_relic_rules", []) if r["kind"] == "defense_penetration"
            )
            defense *= max(0, 1 - penetration)
        if dtype == "weakness":
            # Choose against the acting unit's effective defense; mitigate only once.
            dtype = (
                "physical"
                if max(raw - defense, raw * 0.05) >= max(raw * (1 - resistance / 100), raw * 0.05)
                else "magic"
            )
        if dtype == "physical":
            damage = max(raw - defense, raw * 0.05)
        elif dtype == "magic":
            damage = max(raw * (1 - resistance / 100), raw * 0.05)
        elif dtype == "true":
            damage = raw
        elif dtype == "elemental":
            damage = raw * (1 - self.option("enemy_elemental_resistance", 0, maximum=100) / 100)
        else:
            raise ValueError("未知伤害类型。")
        from rouge.data_ref.relic_damage_factors import parameter_factor

        return (
            damage
            * parameter_factor(self.effects if effects is None else effects, dtype)
            * damage_factor(self.s, dtype)
        )

    def neural(self, events, components, recovery_speed=1):
        threshold = 2000 if self.s.get("enemy_is_boss") else 1000
        initial = self.option("initial_neural_buildup", 0, maximum=threshold)
        remaining = threshold - initial

        def break_end(time):
            if isinstance(recovery_speed, tuple):
                speed, expires = recovery_speed
                accelerated = max(0, expires - time)
                return (
                    time + 10 / speed
                    if accelerated * speed >= 10
                    else time + accelerated + 10 - accelerated * speed
                )
            return time + 10 / recovery_speed

        breaking_until = break_end(0) if self.s.get("enemy_in_neural_break") else -1
        resistance = self.option("enemy_buildup_resistance", 0, maximum=100)
        buildup_factor = math.prod(
            r["value"] for r in self.s.get("_relic_rules", []) if r["kind"] == "buildup_factor"
        )
        burst_times = []
        for time, amount in sorted(events):
            if time < breaking_until:
                continue
            remaining -= amount * (1 - resistance / 100) * buildup_factor
            if remaining <= 1e-9:
                burst_times.append(time)
                remaining = threshold
                breaking_until = break_end(time)
        burst_rules = [r for r in self.s.get("_relic_rules", []) if r["kind"] == "neural_burst_scale"]
        scale = burst_rules[0]["value"] if len(burst_rules) == 1 else 1
        per = self.hit(6000 * scale, "elemental")
        if len(burst_rules) == 1:
            rule = burst_rules[0]
            self.neural_relic_reference = {
                "relic_id": rule["relic_id"],
                "instant_raw_damage": 6000 * scale,
                "instant_adjusted_damage": per,
                "instant_factor": scale,
                "periodic_raw_damage": rule["periodic_raw_damage"],
                "periodic_interval": rule["periodic_interval"],
                "periodic_damage_scheduled": False,
                "preexisting_break_assumed": bool(self.s.get("enemy_in_neural_break")),
            }
        components.append(
            {
                "name": "神经损伤爆发",
                "damage_type": "elemental",
                "hits": len(burst_times),
                "per_hit": per,
                "total": len(burst_times) * per,
                "times_seconds": burst_times,
                "source_unit": "environment",
            }
        )
        return burst_times
