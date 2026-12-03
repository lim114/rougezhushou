from rouge.engine.combat import UnresolvedPhase


def attack(plan):
    if plan.normal:
        plan.regular()
    elif plan.combat.n == 1:
        plan.mode = "infinite"
        plan.duration = plan.window if plan.window is not None else 30
        plan.regular("magic")
        plan.emit(
            "恶业苦果反击",
            plan.attack * plan.bb["atk_scale"],
            "magic",
            plan.combat.option("incoming_hits", 0, maximum=10000, integer=True),
        )
        if plan.timeline.options.get("target_disappears_seconds") == 0:
            counter = plan.components[-1]
            counter.update(
                conditional_hits_reference=counter["hits"],
                conditional_damage_reference=counter["total"],
                hits=0,
                total=0,
            )
    elif plan.combat.n == 2:
        plan.mode = "instant"
        plan.duration = 0 if plan.window is None else plan.window
        plan.emit("盾击三连", plan.attack * plan.bb["attack@atk_scale"], "magic", 3)
        count = plan.combat.option("shield_contact_ticks", 1, maximum=1000, integer=True)
        raw = plan.attack * plan.bb["shield_atk_scale"]
        plan.emit("环绕盾牌", raw, "magic", count)
        plan.emit("盾牌伤害转治疗", plan.combat.hit(raw, "magic") * plan.bb["heal_ratio"], "healing", count)
        plan.unbound_cast_reference = {
            "kind": "shield_contact",
            "parameter_rows": [
                ("盾击段数参数", 3, "段"),
                ("接触判定间隔参数", plan.bb["interval"], "秒"),
                ("声明盾牌接触次数", count, "次"),
                ("盾牌伤转治疗比例", plan.bb["heal_ratio"] * 100, "%"),
            ],
            "notes": [
                "盾击三连与独立盾牌环绕只列条件来源；接触次数不证明投盾、首跳或一圈结束时刻。",
                "治疗依赖盾牌实际造成的伤害；缺少接触时钟时，实际伤害和对应治疗同时未知。",
            ],
        }
        plan.combat.notes.append("环绕盾牌0.5秒为接触判定参数；所选次数只给条件参考，不生成实际接触时刻。")
    else:
        plan.regular("magic", times=2)
        terminal = plan.combat.option("last_stand_seconds", 0, maximum=plan.bb["before_dead_duration"])
        if terminal:
            # The declared terminal duration is not a close timestamp.
            # Even the active-phase hit count depends on when it closes.
            if plan.components[-1]["hits"]:
                plan.components[-1]["actual_total"] = None
            plan.emit("主动关闭后四连击", plan.attack, "magic", 0)
            if (
                plan.duration > 0
                and plan.timeline.options.get("target_disappears_seconds") != 0
                and plan.timeline.options.get("target_windows") != []
            ):
                plan.components[-1]["actual_total"] = None
            plan.mode = "once_deploy"


def apply_talents(self):
    ratio = self.option("current_hp_ratio", 1, maximum=1)
    bb = self.tv.get("鬼之架势", {})
    fraction = min(1, (1 - ratio) / (1 - bb.get("min_hp_ratio", 0.3)))
    self.atk_bonus += bb.get("min_atk", 0) * fraction
    self.res_bonus += bb.get("min_magic_resistance", 0) * fraction


def unresolved_phase(self):
    if self.n == 3 and self.option("last_stand_seconds", 0, maximum=self.bb["before_dead_duration"]) > 0:
        return UnresolvedPhase(
            "主动关闭的绝对时刻和转换后攻击相位未知；尾段时长不扩长观察窗口，关闭前后完整输出未知。",
            reset_initial=False,
            incomplete=False,
        )


def attach_close(self, result, view):
    if view.clock.phase:
        tail = next(c for c in view.full["components"] if c["name"] == "主动关闭后四连击")
        result["manual_close_reference"] = {
            "declared_terminal_seconds": self.option(
                "last_stand_seconds", 0, maximum=self.bb["before_dead_duration"]
            ),
            "terminal_limit_parameter_seconds": self.bb["before_dead_duration"],
            "four_hit_attack_damage_reference": tail["per_hit"] * 4,
            "active_body_damage_reference": sum(
                c["total"] for c in view.full["components"] if c["name"] == "技能攻击"
            ),
            "close_seconds": None,
            "transition_clock_verified": False,
            "terminal_hit_times_seconds": None,
        }
        from rouge.engine.uncertain_sources import mask_pending_damage

        mask_pending_damage(
            result, view.full, view.shown, view.output.normal, view.clock.duration, view.output.cycle
        )
        result["complete"] = False
        result["estimate"]["complete"] = False
