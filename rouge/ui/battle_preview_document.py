"""Prepare the public map and private read-only environment for the local battle reader."""

from collections import defaultdict
from urllib.parse import quote

from rouge.core.resources import DATA
from rouge.data_ref import current_battle_reference as battle
from rouge.data_ref.battle_data import display_cell
from rouge.data_ref.current_enemy_traits import binding_sources
from rouge.data_ref.current_stage_directory import FLOORS, KINDS, detail
from rouge.data_ref.current_stage_objects import player_text
from rouge.data_ref.current_terrain import terrain_info
from rouge.data_ref.enemy_components import component_numbers
from rouge.data_ref.record_flags import active_record
from rouge.data_ref.run_settings import config_data, difficulty_value
from rouge.engine.battle_timeline import stage_pair, timeline
from rouge.engine.current_enemy_environment import stage_environment_reference
from rouge.engine.current_enemy_forecast import _forecasts
from rouge.ui.view_catalog import relic_display_records


def _terrain(tile):
    info = terrain_info(tile)
    if info["kind"] in ("entry", "goal") or tile["tileKey"] in ("tile_hole", "tile_empty"):
        return {"label": info["short_label"], "name": info["name"], "color": info["color"]}
    forbidden = tile["buildableType"] == "NONE"
    high = tile["heightType"] == "HIGHLAND"
    if high:
        label = "高／禁" if forbidden else "高"
        return {"label": label, "name": info["name"] + " · " + label, "color": "#627b89"}
    if forbidden:
        return {"label": "禁", "name": info["name"] + " · 禁部署", "color": "#454954"}
    return {"label": "", "name": info["name"], "color": "#404e56"}


def _object_cards(result, qualified, rows, cols):
    by_selector = {row["source_selector"]: row for row in qualified["entries"]} if qualified else {}
    objects = []
    for container in ("predefines", "hardPredefines"):
        for field in ("characterInsts", "tokenInsts", "characterCards", "tokenCards"):
            for index, raw in enumerate((result["level"].get(container) or {}).get(field) or []):
                selector = f"$.{container}.{field}[{index}]"
                known = by_selector.get(selector)
                name = known["name"] if known else "装置说明暂无资料"
                text = player_text(qualified, known) if known else selector
                cell = display_cell(raw.get("position"), rows, cols) if field.endswith("Insts") else None
                objects.append({"name": name, "text": text, "cell": cell,
                                "hard": container == "hardPredefines", "hidden": raw.get("hidden")})
    return objects


def _movement(enemy, packet):
    exact, entries, _ = binding_sources(enemy["raw_binding"], packet)
    sources = [row["enemyData"] for row in entries] if exact else []
    sources.append(enemy["raw_binding"].get("overwrittenData") or {})
    attributes = ("moveSpeed", "massLevel", "baseAttackTime")
    values = {}
    for source in sources:
        original = source.get("attributes") or {}
        for key in attributes:
            field = original.get(key)
            if field and field["m_defined"]:
                values[key] = field["m_value"]
    return [battle.number(values.get(key)) for key in attributes]


def _relic_asset(identity):
    relative = f"relic-icons/{identity}.png"
    if not (DATA / relative).is_file():
        relative = relic_display_records().get(identity, {}).get("file")
    return quote(relative) if relative and (DATA / relative).is_file() else ""


def run_summary(state, relics):
    held = state.get("relics", {})
    return [{"id": key, "name": battle.plain(relics[key]["name"]), "image": _relic_asset(key),
             "usage": battle.plain(relics[key].get("usage"))}
            for key, raw in held.items() if key in relics and active_record(raw, "held")]


def stage_content(result, packet, objects):
    rows = result["level"]["mapData"]["map"]
    tiles = [_terrain(tile) for tile in result["level"]["mapData"]["tiles"]]
    directory = detail(result["id"])
    row = directory["row"] if directory else {}
    mode = "紧急作战" if result["stage"]["isElite"] else "领袖作战" if result["stage"]["isBoss"] else "普通作战"
    playback = timeline(result)
    current = packet["version"]["current"]["details"]
    prts_ember_trail = battle.prts_ember_trail(result)
    by_enemy = defaultdict(list)
    for entry in result["actions"]:
        for enemy in entry["enemy_candidates"]:
            by_enemy[enemy["key"]].append({"key": entry["key"], "label": battle.action_label(entry),
                                          "text": battle.action_text(entry)})
    return {
        "stage": result["id"], "title": result["name"], "mode": mode,
        "kind": dict(KINDS).get(row.get("play_kind"), mode),
        "floor": dict(FLOORS).get(row.get("floor"), FLOORS[-1][1]),
        "pair": stage_pair(result, packet),
        "grid": [[tiles[index] for index in row] for row in rows],
        "objects": _object_cards(result, objects, len(rows), len(rows[0])),
        "movement": {enemy["key"]: _movement(enemy, packet) for enemy in result["enemies"]},
        "enemies_actions": dict(by_enemy), "playback": playback,
        "relic_catalog": {key: current["items"][key] for key in current["relics"]},
        "prts": prts_ember_trail or (row.get("documented_entry") or {}).get("source_url"),
        "prts_ember_trail": bool(prts_ember_trail),
        "runes": {key: result["level"].get(key) for key in ("runes", "optionalRunes", "globalBuffs")},
    }


def document_payload(panel, content, focus, focus_serial):
    result = panel.result
    run = panel.preview_context
    settings = config_data()
    zone = run.get("zone") or {}
    squad = run.get("squad") or {}
    grades = [int(key) for key, value in result["difficulty_reference"].items()
              if difficulty_value({"value": value["grade"]}) is not None]
    run_grade = difficulty_value(run.get("difficulty"))
    preview = panel.preview_grade
    forecasts = panel.enemy_forecasts
    held = tuple(item["id"] for item in panel.preview_relics) if panel.preview_enemy_relics else ()
    conditions = panel.run_config
    if preview is not None:
        conditions = {**conditions, "difficulty": {"value": preview}}
    if preview is not None or held:
        forecasts = _forecasts(result, conditions, stage_environment_reference, held_relics=held)
    applied = defaultdict(set)
    for row in forecasts.values():
        for identity, attributes in row.get("applied_relic_attributes", {}).items():
            applied[identity].update(attributes)
    attribute_labels = {"maxHp": "生命", "atk": "攻击", "def": "防御",
                        "magicResistance": "法抗", "moveSpeed": "移速"}
    counts, movements = content["playback"]["counts"], content["movement"]
    enemies = []
    for enemy in result["enemies"]:
        key = enemy["key"]
        forecast = forecasts.get(key)
        enemies.append({
            "key": key, "name": enemy["name"], "reference": enemy["reference_index"] + 1,
            "tier": battle.TIERS.get(enemy["tier"], "待确认"),
            "image": panel._enemy_images.get(key, ""),
            "counts": counts.get(key, [0, 0]),
            "stats": component_numbers(forecast),
            "movement": movements[key],
            "mechanics": battle.enemy_text(enemy, forecast),
            "pending": (forecast or {}).get("pending", []),
            "spawns": content["enemies_actions"].get(key, []),
        })
    return {
        **{key: value for key, value in content.items()
           if key not in ("movement", "enemies_actions", "relic_catalog")},
        "enemies": enemies, "focus": focus, "focusSerial": focus_serial,
        "map_image": panel.map_asset, "summary": panel.stage_summary,
        "run_grade": run_grade,
        "grade": preview,
        "grades": grades,
        "has_environment_stats": any(item.get("environment_component") is not None
                                     for item in forecasts.values()),
        "zone": zone.get("name") or settings["zones"].get(zone.get("id"), {}).get("name", "未读"),
        "squad": squad.get("name") or settings["squads"].get(squad.get("id"), {}).get("name", "未读"),
        "include_enemy_relics": panel.preview_enemy_relics,
        "applied_relics": [
            {**item, "attributes": [name for key, name in attribute_labels.items() if key in applied[item["id"]]]}
            for item in panel.preview_relics if item["id"] in applied
        ],
        "other_relics": [item for item in panel.preview_relics if item["id"] not in applied],
        "tomimi": panel.tomimi_button.isEnabled(),
    }
