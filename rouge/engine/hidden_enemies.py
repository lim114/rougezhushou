"""Compare the battle counter with verified ordinary and rare spawn totals."""

from collections import defaultdict
from itertools import product

# Fixed battle packet and independent PRTS ordinary count reference (oldid=448203).
# Modes with incompatible counts or unresolved extra spawn branches are omitted.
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
    "ro6_n_2_3": (27, 28), "ro6_e_2_3": (27, 28),
    "ro6_e_2_4": (21, 21),
    "ro6_n_2_5": (24, 26), "ro6_e_2_5": (26, 28),
    "ro6_n_3_1": (38, 38), "ro6_e_3_1": (38, 38),
    "ro6_n_3_2": (22, 22), "ro6_e_3_2": (24, 24),
    "ro6_n_3_3": (23, 23), "ro6_e_3_3": (24, 24),
    "ro6_n_3_4": (20, 20), "ro6_e_3_4": (20, 20),
    "ro6_n_3_6": (26, 26), "ro6_e_3_6": (26, 26),
    "ro6_n_3_7": (75, 80), "ro6_e_3_7": (85, 90),
    "ro6_n_4_1": (36, 37), "ro6_e_4_1": (41, 42),
    "ro6_n_4_2": (40, 40), "ro6_e_4_2": (42, 42),
    "ro6_n_4_3": (24, 24), "ro6_e_4_3": (25, 25),
    "ro6_n_4_4": (27, 27), "ro6_e_4_4": (31, 31),
    "ro6_n_4_5": (27, 27), "ro6_e_4_5": (27, 27),
    "ro6_n_4_6": (30, 30), "ro6_e_4_6": (31, 31),
    "ro6_n_4_8": (35, 38), "ro6_e_4_8": (35, 38),
    "ro6_n_4_9": (37, 37), "ro6_e_4_9": (37, 37),
    "ro6_n_5_2": (33, 33),
    "ro6_n_5_3": (37, 39), "ro6_e_5_3": (38, 40),
    "ro6_n_5_4": (24, 24), "ro6_e_5_4": (27, 27),
    "ro6_n_5_6": (51, 51), "ro6_e_5_6": (57, 57),
    "ro6_n_5_7": (33, 33), "ro6_e_5_7": (33, 33),
    "ro6_n_5_8": (29, 33), "ro6_e_5_8": (29, 33),
    "ro6_n_5_9": (38, 42), "ro6_e_5_9": (42, 46),
    "ro6_n_6_1": (76, 76), "ro6_e_6_1": (76, 76),
    "ro6_n_6_2": (63, 63), "ro6_e_6_2": (63, 63),
}
_CAGEWEED_ID = "enemy_2152_shezlc"
_HOUND_ID = "enemy_2137_shsdgo"
_HOUND_GROUPS = {"shsdgo", "shsdgo2", "shsdgo3", "shsdgo4"}
_RARE_IDS = frozenset({
    "enemy_2001_duckmi",
    "enemy_2002_bearmi",
    "enemy_2034_sythef",
    "enemy_2085_skzjxd",
})


def _counted_spawns(stage):
    """Derive ordinary bounds and the one independently optional rare group."""
    active_groups = {"raid", "hard"} if stage["stage"]["isElite"] else {"normal"}
    base_count = 0
    groups = defaultdict(list)
    packs = defaultdict(int)
    hounds = defaultdict(int)

    for action in stage["actions"]:
        queue, raw = action["queue"], action["raw"]
        if queue["kind"] != "main":
            continue
        if raw["actionType"] == "SPAWN" and raw["key"] == _HOUND_ID and raw["hiddenGroup"] in _HOUND_GROUPS:
            hounds[raw["hiddenGroup"]] += raw["count"]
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
            base_count += count

    rare_groups = []
    totals = {base_count}
    for choices in groups.values():
        options = [(key, packs[pack] if pack else count) for key, count, pack in choices]
        if any(key in _RARE_IDS for key, _ in options):
            rare_groups.append(options)
        else:
            totals = {base + count for base in totals for _, count in options}

    expected_group = {("", 0)} | {(enemy_id, 1) for enemy_id in _RARE_IDS}
    if len(rare_groups) != 1 or set(rare_groups[0]) != expected_group:
        return None
    return totals, set(hounds.values())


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
    if expected is None or total <= expected[1]:
        return None
    spawns = _counted_spawns(stage)
    if spawns is None:
        return None
    totals, hound_counts = spawns
    if (min(totals), max(totals)) != expected:
        return None

    available = {enemy["id"] for enemy in stage["enemies"]}
    if not _RARE_IDS <= available:
        return None
    # The summoned enemy is a plausible alternative with a mid-battle count.
    cageweed_is_spawned = any(
        action["queue"]["kind"] == "branch"
        and action["raw"]["actionType"] == "SPAWN"
        and action["raw"]["key"] == _CAGEWEED_ID
        for action in stage["actions"]
    )
    if cageweed_is_spawned and _CAGEWEED_ID not in available:
        return None
    hounds = {0} if stage["id"].split("_")[2] == "1" else {0, *hound_counts}
    box = (0, 1) if cageweed_is_spawned else (0,)
    combinations = [
        (rare, hound, cageweed)
        for rare, hound, cageweed in product((0, 1), sorted(hounds), box)
        if total - rare - hound - cageweed in totals
    ]
    if not combinations:
        return None
    compatible = set()
    for rare, hound, cageweed in combinations:
        if rare:
            compatible.update(_RARE_IDS)
        if hound:
            compatible.add(_HOUND_ID)
        if cageweed:
            compatible.add(_CAGEWEED_ID)
    if not compatible <= available:
        return None
    enemies = [enemy for enemy in stage["enemies"] if enemy["id"] in compatible]

    base_min, base_max = expected
    return {
        "base_min": base_min, "base": base_max, "total": total, "enemies": enemies,
        "unique": False, "combinations": combinations,
    }
