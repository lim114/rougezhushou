import math

from rouge.engine.attribute_limits import effective_attack_speed
from rouge.engine.timing import FPS, AttackTimeline, frame_time


class AttackPlan:
    """One cast or normal window. All emitters share its mutable clock and hit ledger."""

    def __init__(self, combat, normal, window):
        self.combat = combat
        self.normal = normal
        self.window = window
        self.bb = {} if self.normal else self.combat.bb
        self.attack = (
            self.combat.base * (1 + self.combat.atk_bonus + self.bb.get("atk", 0)) + self.combat.atk_flat
        )
        self.speed_reference = self.combat.base_speed_reference + self.bb.get("attack_speed", 0)
        from rouge.engine.panel_native_bridge import capture_extended_skill_primitives

        self.native_skill_terms, self.native_skill_qualification = (
            (None, None)
            if self.normal
            else capture_extended_skill_primitives(
                self.combat.s,
                self.combat.n,
                self.combat.a,
                self.combat.base,
                self.combat.atk_bonus,
                self.combat.atk_flat,
                self.combat.as_bonus,
                self.bb,
            )
        )
        self.speed = effective_attack_speed(self.speed_reference)
        self.interval = (self.combat.a["interval"] + self.bb.get("base_attack_time", 0)) * 100 / self.speed
        self.mode = "timed"
        self.duration = max(0, self.combat.skill["duration"]) if not self.normal else self.window
        if not self.normal and self.window is not None:
            self.duration = min(self.duration, self.window)
        self.components = []
        self.neural_events = None
        self.neural_secondary_seeds = []
        self.neural_binding_seeds = []
        self.neural_incoming_pending = False
        self.op = self.combat.s["operator"]
        self.ammo_rounds = None
        self.mantra_attacks = []
        self.drone_trait_reference = None
        self.aglna_attack_phase_reference = None
        self.unbound_cast_reference = None
        self.external_event_reference = None
        self.chen_phase_reference = None
        self.amiya_phase_reference = None
        self.unbound_source_components = None
        self.haruka_healing_reference = None
        self.timeline = AttackTimeline(
            self.combat.s,
            normal=self.normal,
            offset=self.combat.s.get("_timeline_offset_seconds", 0) if self.normal else 0,
        )
        self.healing_targets = self.combat.option("healing_targets", 1, maximum=100, integer=True)

    def emit(self, name, raw, dtype, count, defense=None, resistance=None, effects=None, event_times=None):
        if dtype == "buildup":
            raw *= math.prod(
                r["value"] for r in self.combat.s.get("_relic_rules", []) if r["kind"] == "buildup_factor"
            )
        per_hit = (
            raw
            if dtype in ("healing", "regeneration", "buildup")
            else self.combat.hit(raw, dtype, defense, resistance, effects)
        )
        item = {
            "name": name,
            "damage_type": dtype,
            "hits": count,
            "per_hit": per_hit,
            "total": per_hit * count,
        }
        item["source_unit"] = "operator" if effects is None else "token"
        if event_times is not None:
            item["times_seconds"] = event_times
        self.components.append(item)

    def attack_times(self, seconds=None, target_scope="enemy"):
        horizon = self.duration if seconds is None else max(0, seconds)
        if (
            self.mode == "ammo"
            and self.ammo_rounds is not None
            and (
                self.timeline.mode == "frames"
                or any(r["kind"] == "deployment_attack_speed" for r in self.combat.s.get("_relic_rules", []))
            )
        ):
            horizon = 3600 if self.window is None else self.window
            stream = self.timeline.attacks(
                horizon,
                self.interval,
                self.speed,
                attribute_speed=self.speed_reference,
                limit=self.ammo_rounds,
                target_scope=target_scope,
            )
            return (
                stream.get("emitted_times_seconds", stream["times_seconds"])
                if self.window is None
                else stream["times_seconds"]
            )
        if self.mode == "next_attack" and self.window is None:
            horizon += 1 / FPS
        stream = self.timeline.attacks(
            horizon,
            self.interval,
            self.speed,
            attribute_speed=self.speed_reference,
            limit=1 if self.mode == "next_attack" else None,
            target_scope=target_scope,
        )
        return (
            stream["emitted_times_seconds"]
            if self.timeline.mode == "frames" and self.window is None and not self.normal
            else stream["times_seconds"]
        )

    def attacks(self, seconds=None):
        return len(self.attack_times(seconds))

    def regular(
        self,
        dtype="physical",
        scale=1,
        times=1,
        seconds=None,
        name="技能攻击",
        defense=None,
        resistance=None,
        target_scope=None,
    ):
        scope = target_scope if target_scope is not None else ("friendly" if dtype == "healing" else "enemy")
        events = self.attack_times(seconds, target_scope=scope)
        self.emit(
            name,
            self.attack * scale,
            dtype,
            len(events) * times,
            defense,
            resistance,
            event_times=[t for t in events for _ in range(int(times))]
            if float(times).is_integer()
            else events,
        )

    def instant(self, dtype="physical", scale=1, times=1, name="施放伤害"):
        if (
            self.window == 0
            or self.timeline.options.get("target_disappears_seconds") == 0
            or self.timeline.options.get("target_windows") == []
            or self.timeline.mode == "frames"
            and (
                not self.timeline.selectable(0)
                or self.timeline.unavailable(0)
                or not self.timeline.selectable_lifetime(0)
            )
        ):
            times = 0
        self.emit(name, self.attack * scale, dtype, times)
        if times == 1:
            self.components[-1]["instant_event"] = True

    def damage_healing(self, name, ratio):
        # Keep the dependency until ordered damage modifiers have settled.
        # A damage-based heal must use dealt damage, including the first hit.
        from rouge.data_ref.relic_events import DAMAGE

        sources = [i for i, c in enumerate(self.components) if c["damage_type"] in DAMAGE]
        self.emit(name, 0, "healing", 1)
        self.components[-1]["damage_healing"] = {"sources": sources, "ratio": ratio}

    def finish(self):
        if (
            self.timeline.mode == "frames"
            and self.mode == "next_attack"
            and self.window is None
            and not (self.op == "char_1042_phatm2" and self.combat.n == 1)
        ):
            primary = next((s for s in self.timeline.streams if s["unit"] == self.op), None)
            if primary and primary["release_frames"]:
                self.duration = (primary["release_frames"][-1] + 1) / FPS
                primary["resume_frame"] = max(
                    0, primary["start_frames"][-1] + primary["interval_frames"] - frame_time(self.duration)
                )
        if (
            self.timeline.mode == "frames"
            and self.mode == "ammo"
            and self.ammo_rounds is not None
            and self.window is None
        ):
            primary = next((s for s in self.timeline.streams if s["unit"] == self.op), None)
            self.duration = (
                (primary["release_frames"][-1] + 1) / FPS
                if primary and len(primary["release_frames"]) >= self.ammo_rounds
                else None
            )
        elif (
            self.timeline.mode == "continuous"
            and self.mode == "ammo"
            and self.ammo_rounds is not None
            and self.window is None
            and any(r["kind"] == "deployment_attack_speed" for r in self.combat.s.get("_relic_rules", []))
        ):
            primary = next((s for s in self.timeline.streams if s["unit"] == self.op), None)
            self.duration = (
                primary["times_seconds"][-1]
                if primary and len(primary["times_seconds"]) >= self.ammo_rounds
                else None
            )
        if self.unbound_cast_reference is not None:
            from rouge.engine.uncertain_sources import preserve_unplaced_sources

            self.unbound_cast_reference.update(
                preserve_unplaced_sources(
                    self.components
                    if self.unbound_source_components is None
                    else self.unbound_source_components,
                    window=self.window,
                    target_lifetime=self.timeline.options.get("target_disappears_seconds"),
                )
            )
            if self.amiya_phase_reference is not None and self.unbound_cast_reference["source_possible"]:
                # An empty isolated reference does not bind the absolute phase.
                body_name = (
                    "绝影持续真伤" if self.amiya_phase_reference["kind"] == "tactical_slashes" else "技能攻击"
                )
                next(c for c in self.components if c["name"] == body_name)["actual_total"] = None
        from rouge.data_ref.relic_events import first_damage

        first_extra = first_damage(self.components, self.combat.s, normal=self.normal)
        if first_extra is None:
            self.combat.warnings.append(
                "首伤藏品：存在未排程/期望输出分项或同帧多来源，不能证明首次伤害归属；未套用首伤倍率。"
            )
        after_modifiers = self.combat.strategy.after_modifiers
        if after_modifiers:
            after_modifiers(self)
        for c in self.components:
            dependency = c.get("damage_healing")
            if not dependency:
                continue
            sources = [self.components[i] for i in dependency["sources"]]
            ratio = dependency["ratio"]
            c["total"] = sum(source["total"] for source in sources) * ratio
            if ratio > 0 and any(source.get("actual_total", 0) is None for source in sources):
                c["actual_total"] = None
                c["timing_reference"] = "damage-dependent healing; parent damage clock unverified"
                c["known_healing_sources"] = []
                for source in sources:
                    if source.get("actual_total", 0) is None:
                        continue
                    known = {
                        key: source[key]
                        for key in ("name", "hits", "times_seconds", "instant_event")
                        if key in source
                    }
                    known.update(
                        damage_type="healing",
                        total=source["total"] * ratio,
                        per_hit=source["per_hit"] * ratio,
                    )
                    if "event_amounts" in source:
                        known["event_amounts"] = [amount * ratio for amount in source["event_amounts"]]
                    c["known_healing_sources"].append(known)
            events = []
            for source in sources:
                times = source.get("times_seconds")
                if times is None and source.get("instant_event"):
                    times = [0]
                if times is None:
                    break
                amounts = source.get("event_amounts", [source["per_hit"]] * len(times))
                if len(times) != len(amounts):
                    break
                events.extend((time, amount * ratio) for time, amount in zip(times, amounts))
            else:
                events.sort(key=lambda event: event[0])
                c["times_seconds"] = [time for time, _ in events]
                c["event_amounts"] = [amount for _, amount in events]
                c["hits"] = len(events)
            c["per_hit"] = c["total"] / c["hits"] if c["hits"] else 0
        from rouge.engine.amiya_continuous_reference import preserve_plan

        amiya_continuous_reference = preserve_plan(self.combat.s, self.components, self.duration)
        return {
            **(
                {"amiya_continuous_reference": amiya_continuous_reference}
                if amiya_continuous_reference
                else {}
            ),
            "native_skill_terms": self.native_skill_terms,
            "native_skill_qualification": self.native_skill_qualification,
            "attack": self.attack,
            "attack_speed": self.speed,
            "attack_speed_reference": self.speed_reference,
            "interval": self.interval,
            "duration": self.duration,
            "mode": self.mode,
            "damage": sum(
                c["total"]
                for c in self.components
                if c["damage_type"] not in ("healing", "regeneration", "buildup")
            ),
            "healing": sum(c["total"] for c in self.components if c["damage_type"] == "healing"),
            "components": self.components,
            "neural_events": self.neural_events,
            "drone_trait_reference": self.drone_trait_reference,
            "neural_secondary_seeds": self.neural_secondary_seeds,
            "neural_binding_seeds": self.neural_binding_seeds,
            "neural_incoming_pending": self.neural_incoming_pending,
            "aglna_attack_phase_reference": self.aglna_attack_phase_reference,
            "unbound_cast_reference": self.unbound_cast_reference,
            "external_event_reference": self.external_event_reference,
            "haruka_healing_reference": self.haruka_healing_reference,
            "chen_phase_reference": self.chen_phase_reference,
            "amiya_phase_reference": self.amiya_phase_reference,
            "timing": self.timeline.output(),
        }
