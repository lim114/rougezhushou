"""Compare the battle counter with verified ordinary and rare spawn totals."""

from collections import defaultdict

# Bound 10/16 current battle packet. The per-mode bounds also agree with the
# PRTS count reference (oldid=448203) and the four individual stage pages.
# Black Flow's extra hounds do not spawn on the first floor. The recorded
# base excludes the enemy summoned when a Boxform Cageweed is attacked.
_SOURCE_IDENTITY = "5afaa89bda5cee08b90d0db4f536d70a742755d93f073cfd55257f5fd2fbfc13"
_BASE_RANGES = {
    "ro6_n_1_1": (15, 15),
    "ro6_e_1_1": (14, 14),
    "ro6_n_1_2": (18, 18),
    "ro6_e_1_2": (22, 22),
    "ro6_n_1_3": (15, 15),
    "ro6_e_1_3": (16, 16),
    "ro6_n_1_4": (16, 18),
    "ro6_e_1_4": (16, 18),
}
_CAGEWEED_ID = "enemy_2152_shezlc"
_RARE_IDS = frozenset({
    "enemy_2001_duckmi",
    "enemy_2002_bearmi",
    "enemy_2034_sythef",
    "enemy_2085_skzjxd",
})


def _counted_spawns(stage):
    """Derive ordinary bounds and the one independently optional rare group."""
    active_groups = {"raid", "hard"} if stage["stage"]["isElite"] else {"normal"}
    base_min = base_max = 0
    groups = defaultdict(list)
    packs = defaultdict(int)

    for action in stage["actions"]:
        queue, raw = action["queue"], action["raw"]
        if queue["kind"] != "main":
            continue
        if raw["hiddenGroup"] and raw["hiddenGroup"] not in active_groups:
            continue
        if raw["actionType"] not in {"SPAWN", "EMPTY"}:
            continue

        count = raw["count"] if raw["actionType"] == "SPAWN" else 0
        fragment = (queue["wave"], queue["fragment"])
        group_key, pack_key = raw["randomSpawnGroupKey"], raw["randomSpawnGroupPackKey"]
        pack = (*fragment, pack_key) if pack_key else None
        if pack:
            packs[pack] += count
        if group_key:
            groups[(*fragment, group_key)].append((raw["key"], count, pack))
        elif not pack:
            base_min += count
            base_max += count

    rare_groups = []
    for choices in groups.values():
        options = [(key, packs[pack] if pack else count) for key, count, pack in choices]
        if any(key in _RARE_IDS for key, _ in options):
            rare_groups.append(options)
        else:
            base_min += min(count for _, count in options)
            base_max += max(count for _, count in options)

    expected_group = {("", 0)} | {(enemy_id, 1) for enemy_id in _RARE_IDS}
    if len(rare_groups) != 1 or set(rare_groups[0]) != expected_group:
        return None
    return base_min, base_max


def match_hidden(stage, killed, total):
    """Return the proven extra spawn and every compatible enemy reference.

    A lower total within the ordinary range offers insufficient evidence.
    The caller supplies the uniquely resolved current stage and its counter.
    """
    if stage is None or type(killed) is not int or type(total) is not int:
        return None
    if not 0 <= killed <= total or stage["source_identity"] != _SOURCE_IDENTITY:
        return None

    expected = _BASE_RANGES.get(stage["id"])
    if expected is None or total != expected[1] + 1:
        return None
    if _counted_spawns(stage) != expected:
        return None

    enemies = [enemy for enemy in stage["enemies"] if enemy["id"] in _RARE_IDS]
    if {enemy["id"] for enemy in enemies} != _RARE_IDS:
        return None
    # The summoned enemy is a plausible alternative with a mid-battle count.
    cageweed_is_spawned = any(
        action["queue"]["kind"] == "branch"
        and action["raw"]["actionType"] == "SPAWN"
        and action["raw"]["key"] == _CAGEWEED_ID
        for action in stage["actions"]
    )
    if cageweed_is_spawned:
        cageweed = [enemy for enemy in stage["enemies"] if enemy["id"] == _CAGEWEED_ID]
        if not cageweed:
            return None
        enemies.extend(cageweed)

    base_min, base_max = expected
    return {"base_min": base_min, "base": base_max, "total": total, "enemies": enemies, "unique": False}
