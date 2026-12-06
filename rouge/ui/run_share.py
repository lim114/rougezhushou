"""Portable replay data. Only recognized game data crosses the file boundary."""

from hashlib import sha256
import json
import os
from pathlib import Path
import stat

from rouge.core.constants import NORMAL_GRADES
from rouge.core.formatting import observation_time
from rouge.data_ref.catalog import catalog, operator_profiles, tactical_tools
from rouge.data_ref.knowledge_store import cached_table, data_json
from rouge.data_ref.map_prediction import map_data
from rouge.data_ref.record_flags import active_record
from rouge.data_ref.relic_counter_semantics import (
    RESOURCE_CAPACITY_LABELS,
    RESOURCE_LABELS,
)
from rouge.data_ref.relic_quantities import kettle_copies
from rouge.data_ref.resource_history import numeric_read, read_capacity
from rouge.data_ref.run_settings import config_data, confirmed_config
from rouge.engine.inventory_summary import complete_inventory
from rouge.engine.statistics_samples import numeric_value
from rouge.storage.floor_resources import snapshots
from rouge.data_ref.run_settlement import MANUAL_SOURCE, SETTLEMENT_FIELDS, validate_settlement


SCHEMA = "rouge-run-share-v1"
VALUATION_SOURCE = "screen_read"
MAX_BYTES = 4 * 1024 * 1024
MAX_RECORDS = 20_000
INVENTORY = {
    "relics": (lambda: catalog()["relics"], "held"),
    "tactical_tools": (tactical_tools, "held"),
    "operators": (operator_profiles, "present"),
}
ROUTE_FIELDS = {
    "map_confirmed": "template_id",
    "map_layout_changed": "current_template",
    "map_position_updated": "current",
    "map_node_passed": "node_id",
    "map_node_revealed": "node_id",
    "map_node_content_confirmed": "node_id",
}
NODE_LABELS = {"map_node_passed": "original_type", "map_node_revealed": "type"}


def confirmed_ids(state, group):
    source, flag = INVENTORY[group]
    known = source()
    return sorted(
        identity
        for identity, record in state.get(group, {}).items()
        if identity in known
        and isinstance(record, dict)
        and active_record(record, flag)
    )


def _time(value):
    return value if observation_time(value) != "读取时间未确认" else None


def _key(value, known):
    return value if type(value) is str and value in known else None


@cached_table
def _data_sources():
    zones = config_data()["zones"]
    templates = {zone: {} for zone in zones}
    for template in map_data()["templates"]:
        templates[template["zone_id"]][template["id"]] = {
            node["id"] for node in template["nodes"]
        }
    return zones, templates, set(map_data()["rules"]) | {"林间空地"}


@cached_table
def _titles():
    return (
        {key: row["name"] for key, row in catalog()["stages"].items()},
        {key: row["title"] for key, row in data_json("node-events")["scenes"].items()},
    )


def public_content(content):
    """Project only same-frame catalogue matches. Never export raw dialogue or OCR."""
    if (
        not isinstance(content, dict)
        or content.get("source") != "same_frame_selected_node"
    ):
        return None
    stages, scenes = _titles()
    title = content.get("title")
    if not isinstance(title, str):
        return None
    item = dict(
        kind=content.get("kind"), title=title, source="same_frame_selected_node"
    )
    if item["kind"] == "battle" and title in stages.values():
        sid = _key(content.get("variant_id"), stages)
        item["variant_id"] = sid if stages.get(sid) == title else None
    elif item["kind"] == "event" and title in scenes.values():
        ids = content.get("scene_candidates")
        if (
            not isinstance(ids, list)
            or not ids
            or not all(type(key) is str and scenes.get(key) == title for key in ids)
        ):
            return None
        item["scene_candidates"] = list(dict.fromkeys(ids))
    else:
        return None
    return item


def run_summary(state, *, relics=None, settlement=None):
    zones = config_data()["zones"]
    history = state.get("history", [])
    config = confirmed_config(
        {"run_id": state.get("id"), "config": state.get("config", {})}
    )
    zone_record = state.get("config", {}).get("zone")
    zone = (
        _key(zone_record.get("id"), zones)
        if isinstance(zone_record, dict) and zone_record.get("captured_at") is not None
        else None
    )
    if zone is None:
        zone = next(
            (
                key
                for event in reversed(history)
                if isinstance(event, dict)
                and (key := _key(event.get("zone_id"), zones)) is not None
            ),
            None,
        )
    complete = complete_inventory(state)
    count = len(confirmed_ids(state, "relics") if relics is None else relics)
    copies = kettle_copies(state)
    if copies is not None:
        count += copies - 1
    summary = {
        "started_at": _time(state.get("started_at")),
        "squad": config.get("squad", {}).get("id"),
        "difficulty": config.get("difficulty", {}).get("value"),
        "zone": zone,
        "outcome": None,
        "score": None,
        "seed": None,
        "inventory_complete": complete,
        "confirmed_relics": count if complete or count else None,
        "reading_count": sum(isinstance(event, dict) for event in history),
    }
    valuation = numeric_value(state, "valuation")
    if valuation is not None:
        summary["valuation"] = valuation
        summary["valuation_source"] = VALUATION_SOURCE
    if settlement:
        summary.update(settlement, settlement_source=MANUAL_SOURCE)
    return summary


def _replay_history(state, zones, templates, labels):
    layouts = {}
    resource_reads = {row["index"]: row for row in snapshots(state)}
    for index, event in enumerate(state.get("history", [])):
        if not isinstance(event, dict):
            continue
        zone = _key(event.get("zone_id"), zones)
        if zone is None:
            continue
        kind = event.get("kind")
        common = {"kind": kind, "zone_id": zone, "at": _time(event.get("at"))}
        if index in resource_reads:
            row = resource_reads[index]
            values = {
                key: value
                for key, value in row["values"].items()
                if key in RESOURCE_LABELS
            }
            if values:
                yield {
                    **common,
                    "source": "same_frame_zone_and_resources",
                    "template_id": _key(row.get("template_id"), templates[zone]),
                    "values": values,
                    "capacities": {
                        key: value
                        for key, value in row.get("capacities", {}).items()
                        if key in values
                    },
                }
        elif type(kind) is str and kind in ROUTE_FIELDS:
            field = ROUTE_FIELDS[kind]
            if kind in ("map_confirmed", "map_layout_changed"):
                identity = _key(event.get(field), templates[zone])
                layouts[zone] = identity
            else:
                identity = _key(
                    event.get(field), templates[zone].get(layouts.get(zone), ())
                )
            row = {**common, field: identity}
            if kind == "map_node_content_confirmed":
                content = public_content(event.get("content"))
                if identity is None or content is None:
                    continue
                row["content"] = content
            if kind in NODE_LABELS:
                label = NODE_LABELS[kind]
                row[label] = _key(event.get(label), labels)
            yield row


def _canonical(data):
    return json.dumps(
        data, ensure_ascii=True, separators=(",", ":"), sort_keys=True, allow_nan=False
    ).encode("ascii")


def _check_size(size):
    if size > MAX_BYTES:
        raise ValueError("分享文件超过 4 MiB，无法导入或导出。")


def _check_records(history):
    if len(history) > MAX_RECORDS:
        raise ValueError("分享文件超过 2 万条复盘记录，无法导入或导出。")


def encode_share(state, *, settlement=None):
    zones, templates, labels = _data_sources()
    confirmed = {group: confirmed_ids(state, group) for group in INVENTORY}
    payload = {
        "summary": run_summary(state, relics=confirmed["relics"],
                               settlement=validate_settlement({} if settlement is None else settlement)),
        "history": list(_replay_history(state, zones, templates, labels)),
        "confirmed": confirmed,
    }
    _check_records(payload["history"])
    raw = (
        _canonical(
            {
                "schema": SCHEMA,
                "sha256": sha256(_canonical(payload)).hexdigest(),
                "run": payload,
            }
        )
        + b"\n"
    )
    _check_size(len(raw))
    return raw


def _require(condition):
    if not condition:
        raise ValueError("分享文件包含无效或不支持的数据。")


def _fields(value, keys):
    _require(type(value) is dict and value.keys() == set(keys))


def _unique_pairs(pairs):
    row = dict(pairs)
    _require(len(row) == len(pairs))
    return row


def _nullable_key(value, keys):
    return value is None or _key(value, keys) is not None


def _validate_summary(summary, zones):
    _require(type(summary) is dict)
    added = summary.keys() & {"valuation", "valuation_source", "real_domain", "settlement_source"}
    _fields(
        summary,
        (
            "started_at",
            "squad",
            "difficulty",
            "zone",
            "outcome",
            "score",
            "seed",
            "inventory_complete",
            "confirmed_relics",
            "reading_count",
            *added,
        ),
    )
    _require(summary["started_at"] is None or _time(summary["started_at"]) is not None)
    _require(
        _nullable_key(summary["squad"], config_data()["squads"])
        and _nullable_key(summary["zone"], zones)
    )
    grade = summary["difficulty"]
    _require(grade is None or type(grade) is int and grade in NORMAL_GRADES)
    if "valuation" in summary:
        _require(type(summary["valuation"]) is int and numeric_read(summary["valuation"])
                 and summary.get("valuation_source") == VALUATION_SOURCE)
    else:
        _require("valuation_source" not in summary)
    settlement = validate_settlement({key: summary[key] for key in SETTLEMENT_FIELDS if key in summary})
    if settlement:
        _require(summary.get("settlement_source") == MANUAL_SOURCE)
    else:
        _require("settlement_source" not in summary and "real_domain" not in summary)
    _require(type(summary["inventory_complete"]) is bool)
    count = summary["confirmed_relics"]
    _require(
        (count is None and not summary["inventory_complete"])
        or (
            type(count) is int
            and count >= 0
            and (count > 0 or summary["inventory_complete"])
        )
    )
    _require(type(summary["reading_count"]) is int and summary["reading_count"] >= 0)


def _validate_history(history, zones, templates, labels):
    _require(type(history) is list)
    _check_records(history)
    layouts = {}
    for event in history:
        _require(type(event) is dict and type(event.get("kind")) is str)
        kind = event["kind"]
        zone = _key(event.get("zone_id"), zones)
        _require(
            zone is not None
            and (event.get("at") is None or _time(event["at"]) is not None)
        )
        common = ("kind", "zone_id", "at")
        if kind == "floor_resources_read":
            _fields(event, (*common, "source", "template_id", "values", "capacities"))
            _require(event["source"] == "same_frame_zone_and_resources")
            _require(_nullable_key(event["template_id"], templates[zone]))
            values, capacities = event["values"], event["capacities"]
            _require(type(values) is dict and bool(values) and type(capacities) is dict)
            _require(
                all(
                    key in RESOURCE_LABELS and numeric_read(value)
                    for key, value in values.items()
                )
            )
            _require(
                all(
                    key in RESOURCE_CAPACITY_LABELS
                    and key in values
                    and read_capacity(value, values[key]) is not None
                    for key, value in capacities.items()
                )
            )
        else:
            _require(kind in ROUTE_FIELDS)
            field = ROUTE_FIELDS[kind]
            label = NODE_LABELS.get(kind)
            if kind == "map_node_content_confirmed":
                _fields(event, (*common, field, "content"))
                _require(
                    event[field] is not None
                    and event["content"] is not None
                    and public_content(event["content"]) == event["content"]
                )
            else:
                _fields(event, (*common, field, label) if label else (*common, field))
            if kind in ("map_confirmed", "map_layout_changed"):
                _require(_nullable_key(event[field], templates[zone]))
                layouts[zone] = event[field]
            else:
                _require(
                    _nullable_key(
                        event[field], templates[zone].get(layouts.get(zone), ())
                    )
                )
            if label:
                _require(_nullable_key(event[label], labels))


def decode_share(raw):
    _require(type(raw) is bytes)
    _check_size(len(raw))
    try:
        document = json.loads(raw.decode("utf8"), object_pairs_hook=_unique_pairs)
    except (UnicodeError, RecursionError) as error:
        raise ValueError("分享文件编码或嵌套层级无效。") from error
    _fields(document, ("schema", "sha256", "run"))
    _require(document["schema"] == SCHEMA and type(document["sha256"]) is str)
    run = document["run"]
    _fields(run, ("summary", "history", "confirmed"))
    zones, templates, labels = _data_sources()
    _validate_summary(run["summary"], zones)
    _validate_history(run["history"], zones, templates, labels)
    _fields(run["confirmed"], INVENTORY)
    for group, (source, _) in INVENTORY.items():
        ids = run["confirmed"][group]
        known = source()
        _require(
            type(ids) is list
            and all(_key(identity, known) is not None for identity in ids)
        )
        _require(len(ids) == len(set(ids)))
    _require(run["summary"]["reading_count"] >= len(run["history"]))
    count = run["summary"]["confirmed_relics"]
    ids = run["confirmed"]["relics"]
    _require(
        (not ids and count in (None, 0))
        or (bool(ids) and count is not None and count >= len(ids))
    )
    _require(document["sha256"] == sha256(_canonical(run)).hexdigest())
    return document


def read_share(path):
    path = Path(path)
    _require(path.suffix.lower() == ".json")
    for part in (*reversed(path.parents), path):
        details = part.lstat()
        _require(
            not (
                stat.S_ISLNK(details.st_mode)
                or (os.name == "nt" and details.st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT)
            )
        )
    _require(stat.S_ISREG(details.st_mode))
    with path.open("rb") as stream:
        return decode_share(stream.read(MAX_BYTES + 1))
