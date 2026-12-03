from dataclasses import dataclass

from rouge.data_ref.condition_inputs import read_continuous_attacks
from rouge.engine.timing import phase_totals


@dataclass(frozen=True)
class CycleOutput:
    cycle: float | None
    normal: dict | None
    damage: float | None
    healing: float | None
    phase_damage: float | None
    phase_healing: float | None
    cycle_neural_burst_times: list
    cycle_neural_burst_damage: float


def cycle_output(self, full, clock):
    duration, recharge, sp = clock.duration, clock.recharge, clock.sp
    nonrepeat = clock.nonrepeat
    cycle = duration + recharge if not nonrepeat and duration is not None and recharge is not None else None
    self.s["_timeline_offset_seconds"] = duration or 0
    from rouge.data_ref.relic_events import DAMAGE

    self.s["_first_damage_consumed_in_skill"] = any(
        c["total"] > 0 and c["damage_type"] in DAMAGE and c.get("source_unit", "operator") == "operator"
        for c in full["components"]
    )
    resume = max((s.get("resume_frame", 0) for s in full["timing"]["streams"]), default=0)
    self.s["timing"] = {**self.s.get("timing", {}), "_resume_frames": resume}
    if (
        self.s["operator"] == "char_002_amiya"
        and self.n == 2
        and self.s.get("timing_mode", "frames") == "frames"
    ):
        self.s["timing"]["interrupt_windows"] = [
            *self.s["timing"].get("interrupt_windows", []),
            [duration, duration + sp["values"].get("stun", 0)],
        ]
    normal = (
        self.plan(normal=True, window=recharge)
        if cycle is not None
        and not (sp["sp_type"] == "INCREASE_WHEN_ATTACK" and not read_continuous_attacks(self.s))
        else None
    )
    if self.s["operator"] == "char_4182_oblvns":
        ranged_overridden = self.s.get("module_id") and self.tv.get("颂乐音符", {}).get("max_cnt", 10) > 10
        self.ranged_attack_condition_consumed = not ranged_overridden or normal is not None
    damage = full["damage"] + (normal["damage"] if normal else 0)
    healing = full["healing"] + (normal["healing"] if normal else 0)
    phase_damage, phase_healing = (
        phase_totals(full["components"], duration) if duration is not None else (None, None)
    )
    if cycle is not None and self.s.get("timing_mode", "frames") == "frames":
        inside_damage, inside_healing = phase_totals(full["components"], cycle)
        damage = inside_damage + (normal["damage"] if normal else 0)
        healing = inside_healing + (normal["healing"] if normal else 0)
    cycle_neural_burst_times = []
    cycle_neural_burst_damage = 0
    if normal is not None and full["neural_events"] is not None:
        # Damage from isolated phases cannot be added when their EP state is shared.
        events = full["neural_events"] + [(duration + t, amount) for t, amount in normal["neural_events"]]
        if self.s.get("timing_mode", "frames") == "frames":
            events = [(t, a) for t, a in events if t < cycle]
        bursts = []
        recovery = (1 + self.bb.get("talent@ep_break_recover_speed", 0), duration)
        self.neural(events, bursts, recovery)
        cycle_neural_burst_times = [t for c in bursts for t in c.get("times_seconds", [])]
        cycle_neural_burst_damage = sum(c["total"] for c in bursts)
        separate = sum(
            phase_totals([c], cycle if phase is full else recharge)[0]
            for phase in (full, normal)
            for c in phase["components"]
            if c["name"] == "神经损伤爆发"
        )
        if self.s.get("timing_mode", "frames") != "frames":
            separate = sum(
                c["total"]
                for phase in (full, normal)
                for c in phase["components"]
                if c["name"] == "神经损伤爆发"
            )
        damage = damage - separate + sum(c["total"] for c in bursts)
        self.notes.append(
            "周期神经损伤连续结算技能与充能期，共享已有积累和爆发冷却；不将两个独立爆发算例相加。跨多轮稳态仍需时序校准。"
        )
    return CycleOutput(
        cycle=cycle,
        normal=normal,
        damage=damage,
        healing=healing,
        phase_damage=phase_damage,
        phase_healing=phase_healing,
        cycle_neural_burst_times=cycle_neural_burst_times,
        cycle_neural_burst_damage=cycle_neural_burst_damage,
    )
