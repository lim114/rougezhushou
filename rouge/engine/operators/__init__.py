"""Dispatch by the exact source operator ID. Related skills share one model."""

from collections.abc import Callable
from dataclasses import dataclass

from . import (
    aglna2,
    amiya,
    angel2,
    chen3,
    closur,
    deepcolor,
    gnosis,
    haruka,
    hsgma2,
    ines,
    mantra,
    may,
    medics,
    mizuki,
    myrtle,
    oblvns,
    orchd2,
    phatm2,
    sbell2,
    tacticians,
    vrdant,
    wang,
    wisdel,
    yato2,
)


@dataclass(frozen=True)
class Strategy:
    attack: Callable
    stat_talent: str | None = None
    after_modifiers: Callable | None = None
    talents: Callable | None = None
    phase: Callable | None = None
    cast_details: Callable | None = None
    skill_details: Callable | None = None
    module_details: Callable | None = None
    effect_details: Callable | None = None


STRATEGIES = {
    "char_110_deepcl": Strategy(deepcolor.attack),
    "char_196_sunbr": Strategy(
        medics.attack, phase=medics.unresolved_phase, skill_details=medics.attach_next_heal
    ),
    "char_2025_shu": Strategy(
        medics.attack,
        talents=medics.apply_talents,
        phase=medics.unresolved_phase,
        skill_details=medics.attach_next_heal,
    ),
    "char_298_susuro": Strategy(medics.attack, skill_details=medics.attach_next_heal),
    "char_4228_closur": Strategy(closur.attack, stat_talent="极限调度"),
    "char_1050_chen3": Strategy(chen3.attack, stat_talent="形意洞照"),
    "char_002_amiya": Strategy(amiya.attack),
    "char_1001_amiya2": Strategy(amiya.attack, stat_talent="青色怒火"),
    "char_1037_amiya3": Strategy(amiya.attack, talents=amiya.apply_talents),
    "char_1044_hsgma2": Strategy(
        hsgma2.attack,
        talents=hsgma2.apply_talents,
        phase=hsgma2.unresolved_phase,
        skill_details=hsgma2.attach_close,
    ),
    "char_437_mizuki": Strategy(
        mizuki.attack,
        talents=mizuki.apply_talents,
        phase=mizuki.unresolved_phase,
        skill_details=mizuki.attach_wake,
        module_details=mizuki.attach_module,
    ),
    "char_206_gnosis": Strategy(
        gnosis.attack, phase=gnosis.unresolved_phase, cast_details=gnosis.attach_cast
    ),
    "char_4087_ines": Strategy(
        ines.attack, talents=ines.apply_talents, phase=ines.unresolved_phase, skill_details=ines.attach_dot
    ),
    "char_4202_haruka": Strategy(haruka.attack),
    "char_1046_sbell2": Strategy(
        sbell2.attack, talents=sbell2.apply_talents, skill_details=sbell2.attach_field
    ),
    "char_328_cammou": Strategy(
        tacticians.attack, stat_talent="协调一致", module_details=tacticians.attach_drone
    ),
    "char_1038_whitw2": Strategy(
        tacticians.attack, talents=tacticians.apply_talents, module_details=tacticians.attach_drone
    ),
    "char_4182_oblvns": Strategy(oblvns.attack, stat_talent="毋畏遗忘"),
    "char_1015_aglna2": Strategy(
        aglna2.attack, phase=aglna2.unresolved_phase, skill_details=aglna2.attach_liftoff
    ),
    "char_1042_phatm2": Strategy(
        phatm2.attack, phase=phatm2.unresolved_phase, effect_details=phatm2.attach_bait
    ),
    "char_4204_mantra": Strategy(mantra.attack, after_modifiers=mantra.after_modifiers),
    "char_2027_wang": Strategy(wang.attack),
    "char_1048_orchd2": Strategy(
        orchd2.attack, talents=orchd2.apply_talents, effect_details=orchd2.attach_training
    ),
    "char_1041_angel2": Strategy(angel2.attack, talents=angel2.apply_talents),
    "char_1035_wisdel": Strategy(
        wisdel.attack, phase=wisdel.unresolved_phase, module_details=wisdel.attach_secondary
    ),
    "char_4107_vrdant": Strategy(vrdant.attack, talents=vrdant.apply_talents),
    "char_1029_yato2": Strategy(yato2.attack),
    "char_151_myrtle": Strategy(myrtle.attack),
    "char_133_mm": Strategy(may.attack, talents=may.apply_talents, skill_details=may.attach_airborne),
}
