"""Finite playback of pinned checkpoints and explicit wait parameters."""

from collections import defaultdict

from rouge.data_ref.battle_data import display_cell


WAIT_TYPES = {
    "WAIT_FOR_SECONDS": ("定点停留", "本站"),
    "WAIT_FOR_PLAY_TIME": ("等待开场计时", "开场"),
    "WAIT_CURRENT_FRAGMENT_TIME": ("等待片段计时", "片段"),
    "WAIT_CURRENT_WAVE_TIME": ("等待波次计时", "波次"),
}


def stage_pair(result, packet):
    """A pair is an explicit table link to one locally available variant."""
    stages = packet["version"]["current"]["details"]["stages"]
    stage = result["stage"]
    identity = result["id"]
    if stage["isElite"]:
        linked = stages.get(stage["linkedStageId"])
        candidates = [linked] if linked is not None and not linked["isElite"] else []
    else:
        candidates = [row for row in stages.values()
                      if row["isElite"] and row["linkedStageId"] == identity]
    if len(candidates) != 1:
        return None
    candidate = candidates[0]
    level_key = "levels/" + candidate["levelId"].lower() + ".json"
    return candidate["id"] if level_key in packet["inputs"]["levels"] else None


def _route(raw, rows, cols):
    motion = raw.get("motionMode")
    checkpoints = raw.get("checkpoints") or []
    start = display_cell(raw.get("startPosition"), rows, cols)
    end = display_cell(raw.get("endPosition"), rows, cols)
    if motion not in ("WALK", "FLY"):
        return {"motion": motion, "start": None, "end": None, "steps": [],
                "connect": False, "duration": 0, "original": raw}
    steps = []
    cell = start
    clock = 0.0
    # A spatial station advances by one preview step. This value is presentation
    # pacing and never estimates how long a game unit takes to travel.
    for point in ({"type": "START"}, *checkpoints, {"type": "END"}):
        kind = point["type"]
        if kind in ("MOVE", "APPEAR_AT_POS"):
            cell = display_cell(point.get("position"), rows, cols)
        elif kind == "DISAPPEAR":
            cell = None
        elif kind == "END":
            cell = end
        wait = point.get("time")
        duration = max(0.0, wait) if kind == "WAIT_FOR_SECONDS" and wait is not None else 0.65
        title, scope = WAIT_TYPES.get(kind, ("", ""))
        steps.append({"kind": kind, "cell": cell, "at": clock, "until": clock + duration,
                      "wait": wait if scope else None, "label": title, "scope": scope})
        clock += duration
    return {"motion": motion, "start": start, "end": end, "steps": steps,
            "connect": motion == "WALK" and bool(checkpoints), "duration": clock, "original": raw}


def timeline(result):
    """Use exact main-route references. Keep branches and extra routes unbound."""
    level = result["level"]
    grid = level["mapData"]["map"]
    rows, cols = len(grid), len(grid[0])
    routes = [_route(raw, rows, cols) for raw in level["routes"]]
    extra = [_route(raw, rows, cols) for raw in level.get("extraRoutes") or []]
    groups = {}
    spawns = []
    counts = defaultdict(lambda: [0, 0])
    for entry in result["actions"]:
        raw, queue = entry["raw"], entry["queue"]
        if raw["actionType"] != "SPAWN":
            continue
        main = queue["kind"] == "main"
        if main:
            group = f"wave:{queue['wave']}"
            label = f"第 {queue['wave']} 波"
        else:
            group = f"branch:{queue['branch_index']}"
            label = f"条件分支 {queue['branch_index']}"
        groups[group] = label
        keys = [enemy["key"] for enemy in entry["enemy_candidates"]]
        candidate = (not main or len(keys) != 1 or raw["hiddenGroup"]
                     or raw["randomSpawnGroupKey"] or raw["randomSpawnGroupPackKey"]
                     or raw["randomType"] not in (None, "ALWAYS") or not raw["managedByScheduler"])
        for key in keys:
            counts[key][int(bool(candidate))] += raw["count"]
        index = raw["routeIndex"]
        route = index if main and type(index) is int and 0 <= index < len(routes) else None
        spawns.append({"key": entry["key"], "group": group, "enemies": keys,
                       "route": route, "candidate": bool(candidate), "queue": queue, "original": raw})
    return {"routes": routes, "extra": extra, "groups": groups, "spawns": spawns, "counts": dict(counts)}
