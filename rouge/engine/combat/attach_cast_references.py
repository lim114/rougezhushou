def attach_cast_references(self, result, view):
    if view.full["haruka_healing_reference"] is not None:
        result["haruka_healing_reference"] = {
            **view.full["haruka_healing_reference"],
            "window_reference": view.shown["haruka_healing_reference"],
        }
        if not view.full["haruka_healing_reference"].get("selected_static_reference"):
            result["estimate"]["notes"].append(
                "遥的普通治疗人数按已核特性和当前技能参数列满额潜在参考；未证明实际友方获取、模组附着或当前客户端。特性人数与当前技能增加人数分别保留，额外份额仅为组合条件来源。"
            )
    if view.full["external_event_reference"] is not None:
        result["external_event_reference"] = {
            **view.full["external_event_reference"],
            "window_reference": view.shown["external_event_reference"],
            "actual_event_times_seconds": None,
        }
        from rouge.engine.uncertain_sources import (
            mask_pending_damage,
            mask_pending_healing,
        )

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        mask_pending_healing(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["complete"] = False
        result["estimate"]["complete"] = False
    if view.full["unbound_cast_reference"] is not None:
        result["unbound_cast_reference"] = {
            **view.full["unbound_cast_reference"],
            "window_reference": view.shown["unbound_cast_reference"],
            "actual_hit_times_seconds": None,
            "actual_end_seconds": None,
        }
        from rouge.engine.uncertain_sources import (
            mask_pending_damage,
            mask_pending_healing,
        )

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        mask_pending_healing(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["timing"]["phase_clock_unbound"] = True
        if view.full["unbound_cast_reference"]["kind"] == "wang_traps":
            result["active_resource_reference"] = {
                "direct_enemy_damage": 0,
                "granted_stones_parameter": self.bb["cnt"],
                "passive_event_attribution_verified": False,
            }
            if self.n in (1, 2):
                result["estimate"]["skill"]["total_damage"] = 0
                if "known_damage_subtotals" in result:
                    result["known_damage_subtotals"]["total_damage"] = 0
        result["complete"] = False
        result["estimate"]["complete"] = False
    if view.full["amiya_phase_reference"] is not None:
        result["amiya_phase_reference"] = {
            **view.full["amiya_phase_reference"],
            "window_reference": view.shown["amiya_phase_reference"],
        }
        result["complete"] = False
        result["estimate"]["complete"] = False
    if view.full["chen_phase_reference"] is not None:
        result["chen_phase_reference"] = {
            **view.full["chen_phase_reference"],
            "window_reference": view.shown["chen_phase_reference"],
        }
        if self.n == 3:
            from rouge.engine.uncertain_sources import mask_pending_damage

            mask_pending_damage(
                result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
            )
        result["complete"] = False
        result["estimate"]["complete"] = False
