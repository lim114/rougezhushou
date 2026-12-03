import math
from dataclasses import dataclass

from rouge.data_ref.condition_inputs import read_continuous_attacks
from rouge.engine.relic_rules import recharge_requirement
from rouge.engine.timing import (
    FPS,
    charge_seconds,
    finite,
    frame_time,
    has_periodic_sp,
    mixed_charge_seconds,
    periodic_charge_seconds,
)

from . import UnresolvedPhase


@dataclass(frozen=True)
class SkillClock:
    sp: dict
    recharge_cost: float | None
    rate: float | None
    initial: float | None
    recharge: float | None
    first: float | None
    mode: str
    observation_seconds: float | None
    total_damage: float | None
    total_healing: float | None
    duration: float | None
    phase: UnresolvedPhase | None
    nonrepeat: bool
    sp_events: dict


def skill_clock(self, full, shown):
    sp = self.skill
    recharge_cost = recharge_requirement(self.s, sp["sp_cost"])
    rate = self.a["sp_recovery"] + self.total("sp_recovery") + self.sp_extra
    initial = sp["initial_sp"] + self.initial_bonus
    mixed_recovery = None
    if sp["sp_type"] == "INCREASE_WITH_TIME":
        recharge = recharge_cost / rate if rate > 0 else None
        first = max(0, sp["sp_cost"] - initial) / rate if rate > 0 else None
        if self.s["operator"] == "char_1048_orchd2" and self.n == 1 and self.s.get("double_charge", True):
            recharge = recharge_requirement(self.s, 2 * sp["sp_cost"]) / rate if rate > 0 else None
            first = max(0, 2 * sp["sp_cost"] - initial) / rate if rate > 0 else None
        if self.s["operator"] == "char_002_amiya" and read_continuous_attacks(self.s):
            attack_sp = self.talent("情绪吸收", "amiya_t_1[atk].sp")

            def time_to_charge(required, stun=0):
                if required <= 0:
                    return 0
                if rate <= 0 and attack_sp <= 0:
                    return None
                time = stun
                charge = rate * stun
                while charge < required:
                    wait = (required - charge) / rate if rate > 0 else math.inf
                    if wait <= self.normal_interval:
                        return time + wait
                    time += self.normal_interval
                    charge += rate * self.normal_interval + attack_sp
                return time

            first = time_to_charge(max(0, sp["sp_cost"] - initial))
            recharge = (
                (max(sp["values"].get("stun", 0), recharge_cost / rate) if rate > 0 else None)
                if (
                    self.s.get("timing_mode", "frames") == "continuous"
                    and (
                        self.s.get("timing", {}).get("target_disappears_seconds") == 0
                        or full.get("amiya_continuous_reference", {}).get("enemy_source_excluded")
                    )
                )
                else time_to_charge(recharge_cost, sp["values"].get("stun", 0))
            )
            if self.s.get("timing_mode", "frames") == "frames":
                first = mixed_charge_seconds(
                    self.s,
                    max(0, sp["sp_cost"] - initial),
                    rate,
                    attack_sp,
                    self.normal_interval,
                    self.base_speed,
                    attribute_speed=self.base_speed_reference,
                    initial=True,
                )
                mixed_recovery = (attack_sp, sp["values"].get("stun", 0))
            self.notes.append(
                "术师阿米娅自然充能与攻击额外技力按事件共同计算；精神爆发后晕眩期间停止攻击，技力自然回复继续。未额外假设击倒回技力。"
            )
        elif any(
            r["kind"] == "attack_sp" for r in self.s.get("_relic_rules", [])
        ) and read_continuous_attacks(self.s):
            first = mixed_charge_seconds(
                self.s,
                max(0, sp["sp_cost"] - initial),
                rate,
                0,
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                initial=True,
            )
            mixed_recovery = (0, 0)
    elif sp["sp_type"] == "INCREASE_WHEN_ATTACK" and (
        read_continuous_attacks(self.s) or has_periodic_sp(self.s)
    ):
        recharge = charge_seconds(
            self.s,
            sp["sp_cost"],
            sp["sp_increment"],
            self.normal_interval,
            self.base_speed,
            attribute_speed=self.base_speed_reference,
            wait_next_attack=full["mode"] == "next_attack",
        )
        first = charge_seconds(
            self.s,
            max(0, sp["sp_cost"] - initial),
            sp["sp_increment"],
            self.normal_interval,
            self.base_speed,
            attribute_speed=self.base_speed_reference,
            initial=True,
            wait_next_attack=full["mode"] == "next_attack",
        )
    elif sp["sp_type"] == "INCREASE_WHEN_TAKEN_DAMAGE":
        incoming = self.option("incoming_attack_interval", 0, maximum=3600)
        recharge = math.ceil(recharge_cost / sp["sp_increment"]) * incoming if incoming > 0 else None
        first = (
            math.ceil(max(0, sp["sp_cost"] - initial) / sp["sp_increment"]) * incoming
            if incoming > 0
            else None
        )
        if has_periodic_sp(self.s):
            recharge = periodic_charge_seconds(
                self.s,
                sp["sp_cost"],
                sp["sp_increment"],
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                incoming_interval=incoming,
            )
            first = periodic_charge_seconds(
                self.s,
                max(0, sp["sp_cost"] - initial),
                sp["sp_increment"],
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                initial=True,
                incoming_interval=incoming,
            )
    else:
        recharge = first = None
    mode = full["mode"]
    observation_seconds = (
        self.s["window_seconds"] if mode == "ammo" and "window_seconds" in self.s else shown["duration"]
    )
    total_damage = full["damage"]
    total_healing = full["healing"]
    duration = full["duration"]
    resolve_phase = self.strategy.phase
    phase = resolve_phase(self) if resolve_phase else None
    if phase:
        duration = recharge = None
        if phase.reset_initial:
            first = 0.0 if initial >= sp["sp_cost"] else None
        self.notes.append(phase.note)
    if full["unbound_cast_reference"] is not None:
        duration = None
        recharge = None
        self.notes.append(
            "未绑定实际命中和结束时钟的多段来源只列条件参考，未用瞬时触发分类推导0秒结束或完整充能周期。"
        )
    if mode == "ammo" and duration is None:
        total_damage = total_healing = None
    if mode in ("deployment", "passive"):
        first = 0
        recharge = None
    nonrepeat = mode in (
        "infinite",
        "passive",
        "switch",
        "once",
        "once_deploy",
        "deployment",
        "triggered_ammo",
    )
    if (
        self.s["operator"] == "char_298_susuro"
        and self.n == 2
        and self.option("casts_used", 0, maximum=2, integer=True) >= 1
    ):
        nonrepeat = True
    if mode in ("infinite", "switch", "passive"):
        duration = None
        total_damage = total_healing = None
        self.notes.append(
            "没有固定的完整技能持续/总量或可重复回转；显示指定观察窗口的伤害与平均输出，默认窗口30秒。"
        )
    if mode == "triggered_ammo":
        total_damage = total_healing = None
        self.notes.append("完整布子弹药技能总量未知；当前棋子触发数量仅为情景总量。")
    if self.s["operator"] == "char_1050_chen3" and self.n == 2:
        nonrepeat = True
        self.notes.append(
            "斩击结束与强化阶段的绝对起点未确认，完整持续、结束后充能与完整回转保持未知；孤立强化参考不作为开启后的实际命中时钟。"
        )
    if self.s.get("timing_mode", "frames") == "frames":
        if first is not None:
            first = frame_time(first) / FPS
        if duration is not None:
            duration = frame_time(duration) / FPS
        lockout = self.value(
            self.s.get("timing", {}).get("sp_lockout_extra_seconds", 0), "额外阻回秒数", maximum=3600
        )
        if duration is not None and mixed_recovery is not None:
            resume = max((s.get("resume_frame", 0) for s in full["timing"]["streams"]), default=0)
            recharge = mixed_charge_seconds(
                self.s,
                sp["sp_cost"],
                rate,
                mixed_recovery[0],
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                offset=duration,
                stun=mixed_recovery[1],
                resume=resume,
                blocked_seconds=lockout,
            )
        if (
            duration is not None
            and sp["sp_type"] == "INCREASE_WHEN_ATTACK"
            and (read_continuous_attacks(self.s) or has_periodic_sp(self.s))
        ):
            resume = max((s.get("resume_frame", 0) for s in full["timing"]["streams"]), default=0)
            recharge = charge_seconds(
                self.s,
                sp["sp_cost"],
                sp["sp_increment"],
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                offset=duration + lockout,
                resume=max(0, resume - frame_time(lockout)),
                wait_next_attack=full["mode"] == "next_attack",
            )
        if duration is not None and sp["sp_type"] == "INCREASE_WHEN_TAKEN_DAMAGE" and has_periodic_sp(self.s):
            recharge = periodic_charge_seconds(
                self.s,
                sp["sp_cost"],
                sp["sp_increment"],
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                offset=duration + lockout,
                incoming_interval=self.option("incoming_attack_interval", 0, maximum=3600),
            )
        if recharge is not None:
            recharge = frame_time(recharge + (0 if mixed_recovery is not None else lockout)) / FPS
        if recharge is not None:
            recharge = max(
                recharge,
                math.ceil(finite(self.s.get("timing", {}).get("post_skill_lock_frames", 0), "技能结束硬直帧"))
                / FPS,
            )
    from rouge.engine.sp_events import charge as event_charge
    from rouge.engine.sp_events import has_event_sp

    if (
        self.s.get("timing_mode", "frames") == "continuous"
        and duration is not None
        and any(
            r["kind"] == "deployment_attack_speed"
            or r["kind"] == "periodic_sp"
            and r.get("clock") == "deployment"
            for r in self.s.get("_relic_rules", [])
        )
    ):
        lockout = finite(self.s.get("timing", {}).get("sp_lockout_extra_seconds", 0), "额外阻回秒数", 3600)
        if mixed_recovery is not None:
            recharge = mixed_charge_seconds(
                self.s,
                sp["sp_cost"],
                rate,
                mixed_recovery[0],
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                offset=duration,
                stun=mixed_recovery[1],
                blocked_seconds=lockout,
            )
        elif sp["sp_type"] == "INCREASE_WHEN_ATTACK" and (
            read_continuous_attacks(self.s) or has_periodic_sp(self.s)
        ):
            recharge = charge_seconds(
                self.s,
                sp["sp_cost"],
                sp["sp_increment"],
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                offset=duration + lockout,
                wait_next_attack=full["mode"] == "next_attack",
            )
            if recharge is not None:
                recharge += lockout
        elif sp["sp_type"] == "INCREASE_WHEN_TAKEN_DAMAGE" and has_periodic_sp(self.s):
            recharge = periodic_charge_seconds(
                self.s,
                sp["sp_cost"],
                sp["sp_increment"],
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                offset=duration + lockout,
                incoming_interval=self.option("incoming_attack_interval", 0, maximum=3600),
            )
            if recharge is not None:
                recharge += lockout
    sp_events = {}
    if has_event_sp(self.s) and mode not in ("deployment", "passive"):
        cost = sp["sp_cost"] * (
            2
            if self.s["operator"] == "char_1048_orchd2" and self.n == 1 and self.s.get("double_charge", True)
            else 1
        )
        attack_sp = (
            self.talent("情绪吸收", "amiya_t_1[atk].sp") if self.s["operator"] == "char_002_amiya" else 0
        )
        sp_events["initial"] = event_charge(
            self.s,
            sp,
            max(0, cost - initial),
            rate,
            self.normal_interval,
            self.base_speed,
            attribute_speed=self.base_speed_reference,
            initial=True,
            attack_sp=attack_sp,
            wait_next_attack=mode == "next_attack",
        )
        first = sp_events["initial"]["seconds"]
        if not nonrepeat and duration is not None:
            resume = max((s.get("resume_frame", 0) for s in full["timing"]["streams"]), default=0)
            sp_events["cycle"] = event_charge(
                self.s,
                sp,
                cost,
                rate,
                self.normal_interval,
                self.base_speed,
                attribute_speed=self.base_speed_reference,
                offset=duration,
                resume=resume,
                attack_sp=attack_sp,
                wait_next_attack=mode == "next_attack",
                stun=sp["values"].get("stun", 0)
                if self.s["operator"] == "char_002_amiya" and self.n == 2
                else 0,
            )
            recharge = sp_events["cycle"]["seconds"]
        else:
            recharge = None
    if phase and phase.reset_initial:
        recharge = None
        first = 0.0 if initial >= sp["sp_cost"] else None
    if self.shu_periodic_sp_reference is not None:
        self.shu_periodic_sp_reference["independent_sp_clock_reference"] = {
            "initial_seconds": first,
            "recharge_seconds": recharge,
            "excludes_four_sui_periodic_credit": True,
        }
        first = 0.0 if initial >= sp["sp_cost"] else None
        recharge = None
    return SkillClock(
        sp=sp,
        recharge_cost=recharge_cost,
        rate=rate,
        initial=initial,
        recharge=recharge,
        first=first,
        mode=mode,
        observation_seconds=observation_seconds,
        total_damage=total_damage,
        total_healing=total_healing,
        duration=duration,
        phase=phase,
        nonrepeat=nonrepeat,
        sp_events=sp_events,
    )
