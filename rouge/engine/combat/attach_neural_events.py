from rouge.engine.timing import phase_totals


def attach_neural_events(self, result, view):
    if hasattr(self, "neural_relic_reference"):
        result["neural_relic_reference"] = {
            **self.neural_relic_reference,
            "cast_burst_times": [
                t
                for c in view.full["components"]
                if c["name"] == "神经损伤爆发"
                for t in c.get("times_seconds", [])
            ],
            "window_burst_times": [
                t
                for c in view.shown["components"]
                if c["name"] == "神经损伤爆发"
                for t in c.get("times_seconds", [])
            ],
            "cycle_burst_times": view.output.cycle_neural_burst_times,
        }
    if view.full["neural_incoming_pending"] or view.shown["neural_incoming_pending"]:
        result["neural_incoming_reference"] = {
            "talent": "堕梦",
            "attacks_requested": int(self.option("enemy_attack_count", 0, maximum=10000, integer=True)),
            "buildup_per_attack": self.talent("堕梦", "value"),
            "events_scheduled": False,
            "attack_times_seconds": None,
            "affected_damage_phases": {
                "cast": view.full["neural_incoming_pending"],
                "window": view.shown["neural_incoming_pending"],
                "cycle": view.full["neural_incoming_pending"] and view.output.cycle is not None,
            },
            "excluded_burst_damage": {
                "cast": sum(c["total"] for c in view.full["components"] if c["name"] == "神经损伤爆发"),
                "phase": phase_totals(
                    [c for c in view.full["components"] if c["name"] == "神经损伤爆发"], view.clock.duration
                )[0]
                if view.clock.duration is not None
                else 0,
                "window": sum(c["total"] for c in view.shown["components"] if c["name"] == "神经损伤爆发"),
                "cycle": view.output.cycle_neural_burst_damage,
            },
        }
    if view.full["neural_binding_seeds"] or view.shown["neural_binding_seeds"]:
        result["neural_s1_reference"] = {
            "skill": "暗夜回声",
            "direct_buildup_ratio": self.talent("形为心役", "attack@ep_damage_ratio"),
            "direct_buildup_raw": view.full["attack"] * self.talent("形为心役", "attack@ep_damage_ratio"),
            "binding_multiplier": self.bb["ep_damage_scale"],
            "binding_duration_seconds": self.bb["unmove"],
            "first_attachment_verified": False,
            "refresh_order_verified": False,
            "binding_multiplier_applied": False,
            "qualified_hit_times": {
                "cast": view.full["neural_binding_seeds"],
                "window": view.shown["neural_binding_seeds"],
            },
            "affected_damage_phases": {
                "cast": bool(view.full["neural_binding_seeds"]),
                "window": bool(view.shown["neural_binding_seeds"]),
                "cycle": False,
            },
            "excluded_burst_damage": {
                "cast": sum(c["total"] for c in view.full["components"] if c["name"] == "神经损伤爆发"),
                "phase": 0,
                "window": sum(c["total"] for c in view.shown["components"] if c["name"] == "神经损伤爆发"),
                "cycle": 0,
            },
        }
    if view.full["neural_secondary_seeds"] or view.shown["neural_secondary_seeds"]:
        cast_bursts = [c for c in view.full["components"] if c["name"] == "神经损伤爆发"]
        result["neural_skill_reference"] = {
            "skill": "空剧场",
            "periodic_buildup_ratio": self.bb["ep_damage_ratio"],
            "periodic_buildup_raw": view.full["attack"] * self.bb["ep_damage_ratio"],
            "periodic_interval": self.bb["interval"],
            "first_tick_seconds": None,
            "secondary_events_scheduled": False,
            "qualified_seed_times": {
                "cast": view.full["neural_secondary_seeds"],
                "window": view.shown["neural_secondary_seeds"],
            },
            "affected_damage_phases": {
                "cast": bool(view.full["neural_secondary_seeds"]),
                "window": bool(view.shown["neural_secondary_seeds"]),
                "cycle": bool(view.full["neural_secondary_seeds"]) and view.output.cycle is not None,
            },
            # These direct-only bursts cannot be claimed as the real
            # sequence when an unplaced secondary source changes EP state.
            "excluded_burst_damage": {
                "cast": sum(c["total"] for c in cast_bursts),
                "phase": phase_totals(cast_bursts, view.clock.duration)[0]
                if view.clock.duration is not None
                else 0,
                "window": sum(c["total"] for c in view.shown["components"] if c["name"] == "神经损伤爆发"),
                "cycle": view.output.cycle_neural_burst_damage,
            },
        }
