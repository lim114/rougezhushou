"""Explicit operator models over pinned game data; deterministic single-target estimates.

Each emitted hit is mitigated separately. Conditional events are scenario inputs,
never inferred from a character's name or from another operator's controls.
"""

from dataclasses import dataclass

from rouge.data_ref.catalog import catalog

from .combat.attach_cast_references import attach_cast_references
from .combat.attach_neural_events import attach_neural_events
from .combat.attributes import CombatAttributes
from .combat.attributes import selected_talents as selected_talents
from .combat.cycle_output import CycleOutput, cycle_output
from .combat.skill_clock import SkillClock, skill_clock
from .combat.timeline import AttackPlan


@dataclass(frozen=True)
class CastResult:
    full: dict
    shown: dict
    clock: SkillClock
    output: CycleOutput


class Combat(CombatAttributes):
    def __init__(self, scenario, attributes):
        super().__init__(scenario, attributes, catalog()["operators"][scenario["operator"]])

    def plan(self, normal=False, window=None):
        plan = AttackPlan(self, normal, window)
        strategy = self.strategy
        if strategy is None:
            raise ValueError("该干员的明确技能模型尚未实现。")
        strategy.attack(plan)
        return plan.finish()

    def calculate(self):
        self.ranged_attack_condition_consumed = False
        if (
            self.s["operator"] == "char_298_susuro"
            and self.n == 2
            and self.option("casts_used", 0, maximum=2, integer=True) >= 2
        ):
            raise ValueError("深度治疗本场已使用两次，不能再次开启。")
        full = self.plan()
        shown = self.plan(window=self.s["window_seconds"]) if "window_seconds" in self.s else full
        if (
            "window_seconds" not in self.s
            and self.s.get("timing_mode", "frames") == "frames"
            and full["duration"]
        ):
            shown = self.plan(window=full["duration"])
        clock = skill_clock(self, full, shown)
        output = cycle_output(self, full, clock)
        inventory = self.s.get("inventory_status")
        unconfirmed = self.s.get("unconfirmed_training", [])
        if unconfirmed:
            self.notes.insert(0, "尚未从画面确认：" + "、".join(unconfirmed) + "；当前为已标注的培养预览。")
        if inventory and not inventory.get("complete"):
            self.notes.insert(
                0, f"本局藏品读取未完整：已确认{inventory.get('recognized', 0)}件；沿用本局已确认记录。"
            )
        if self.s.get("module_id"):
            module = next(m for m in self.p["modules"] if m["id"] == self.s["module_id"])
            elite = self.s.get("elite", 2)
            level = self.s.get("level") or self.p["phases"][elite]["max_level"]
            if elite < module["unlock_elite"] or level < module["unlock_level"]:
                self.notes.append("所选模组未满足当前精英阶段或等级门槛，本次未计模组基础属性与能力覆盖。")
        if self.module_parts:
            self.notes.append(
                "已计模组基础属性与适用天赋数据覆盖；未建模的新增模组特性/隐藏战斗脚本不自动推断。"
            )
        self.notes.append("单目标持续存活、供靶/满额受疗情景；难度、分队、特训和条件藏品尚未完整套用。")
        complete = (
            not (clock.phase and clock.phase.incomplete)
            and not self.warnings
            and not unconfirmed
            and not self.module_parts
            and (not inventory or inventory.get("complete"))
        )
        result = {
            "attack": shown["attack"],
            "total_damage": shown["damage"],
            "total_healing": shown["healing"],
            "attack_speed": shown["attack_speed"],
            "base_attack_speed": self.base_speed,
            "attack_speed_reference": shown["attack_speed_reference"],
            "base_attack_speed_reference": self.base_speed_reference,
            "interval_seconds": shown["interval"],
            "components": shown["components"],
            "applied_effects": self.effects,
            "inapplicable_relics": self.inapplicable,
            "complete": not self.warnings,
            "warnings": self.warnings,
            "complete_definition": "complete仅表示所选藏品规则支持；不代表完整战斗模拟。",
            "scope": "单个持续命中目标的明确技能情景；多段逐段结算防御。",
            "timing": shown["timing"],
        }
        result["timing"]["recharge_streams"] = output.normal["timing"]["streams"] if output.normal else []
        result["estimate"] = {
            "_panel_native_terms": {"normal": self.native_normal_terms, "skill": full["native_skill_terms"]},
            "_panel_native_skill_qualification": full["native_skill_qualification"],
            "base_stats": self.stats,
            **({"sp_events": clock.sp_events} if clock.sp_events else {}),
            "skill": {
                "name": clock.sp["name"],
                "initial_seconds": clock.first,
                "recharge_seconds": clock.recharge,
                "cycle_seconds": output.cycle,
                "duration_seconds": clock.duration,
                "total_damage": clock.total_damage,
                "total_healing": clock.total_healing,
                "phase_damage": output.phase_damage,
                "phase_healing": output.phase_healing,
                "cycle_dps": output.damage / output.cycle if output.cycle else None,
                "cycle_hps": output.healing / output.cycle if output.cycle else None,
                "cycle_damage": output.damage if output.cycle else None,
                "cycle_healing": output.healing if output.cycle else None,
                "skill_attack": full["attack"],
                "skill_attack_speed": full["attack_speed"],
                "skill_attack_speed_reference": full["attack_speed_reference"],
                "sp_recovery_per_second": clock.rate if clock.sp["sp_type"] == "INCREASE_WITH_TIME" else None,
                "mode": clock.mode,
                "hit_counts": {
                    name: sum(c["hits"] for c in full["components"] if c["name"] == name)
                    for name in sorted({c["name"] for c in full["components"]})
                },
                "window_seconds": clock.observation_seconds,
                "window_healing": shown["healing"],
                "window_dps": shown["damage"] / clock.observation_seconds
                if clock.observation_seconds
                else None,
                "window_hps": shown["healing"] / clock.observation_seconds
                if clock.observation_seconds
                else None,
            },
            "training": {
                "elite": self.s.get("elite", 2),
                "level": self.s.get("level") or self.p["phases"][self.s.get("elite", 2)]["max_level"],
                "trust": self.s.get("trust", 100),
                "potential": self.s.get("potential", 1),
                "module_id": self.s.get("module_id"),
                "module_level": self.s.get("module_level", 0),
            },
            "complete": complete,
            "warnings": self.warnings,
            "notes": list(dict.fromkeys(self.notes))
            + ["连续供靶、按完整攻击间隔估算；未模拟首击前后摇、帧取整及移动。"],
            "scenario_scope": result["scope"],
        }
        from rouge.data_ref.mei_module_reference import (
            reference as mei_module_reference,
        )

        mei_reference, _ = mei_module_reference(self.p, self.s, self.module_parts)
        if mei_reference is not None:
            result["mei_airborne_module_reference"] = mei_reference
        if full["drone_trait_reference"]:
            result["drone_trait_reference"] = full["drone_trait_reference"]
        # Preserve insertion order around the shared cast, module and neural references.
        strategy = self.strategy
        view = CastResult(full, shown, clock, output)
        if strategy.cast_details:
            strategy.cast_details(self, result, view)
        attach_cast_references(self, result, view)
        if strategy.skill_details:
            strategy.skill_details(self, result, view)
        if full.get("amiya_continuous_reference"):
            from rouge.engine.amiya_continuous_reference import (
                attach_result as attach_amiya_continuous,
            )

            attach_amiya_continuous(
                result,
                self.s,
                full,
                shown,
                output.normal,
                clock.duration,
                output.cycle,
                rate=clock.rate,
                cost=clock.recharge_cost,
                attack_credit=self.talent("情绪吸收", "amiya_t_1[atk].sp"),
            )
        if self.gnosis_isw_a_reference:
            from rouge.engine.gnosis_module_reference import attach_result

            attach_result(
                result, self.gnosis_isw_a_reference, full, shown, output.normal, clock.duration, output.cycle
            )
        if strategy.module_details:
            strategy.module_details(self, result, view)
        attach_neural_events(self, result, view)
        if strategy.effect_details:
            strategy.effect_details(self, result, view)
        if self.shu_periodic_sp_reference is not None:
            result["shu_periodic_sp_reference"] = self.shu_periodic_sp_reference
            result["timing"]["phase_clock_unbound"] = True
            result["timing"]["resource_and_damage_shared_clock"] = False
            result["complete"] = result["estimate"]["complete"] = False
            result["scope"] = result["estimate"]["scenario_scope"] = (
                "所选技能阶段与观察窗口沿用明确情景；四岁周期技力首跳与阻回归属未核验，完整资源回转未知。"
            )
            result["estimate"]["notes"].append(
                "四岁条件下保留攻击力加成与4秒获得1点技力原参数；周期首跳、计时起点、重置和阻回期间归属未核验，"
                "不折算成自然回复速度，不用其它来源的充能算例证明完整初动、结束后充能或周期。"
            )
        from rouge.data_ref.susuro_healing import attach_result as attach_susuro_healing

        attach_susuro_healing(result, self.susuro_module_healing_reference)
        from rouge.data_ref.guardian_healing import (
            attach_result as attach_guardian_healing,
        )

        attach_guardian_healing(result, self.guardian_module_healing_reference)
        return result
