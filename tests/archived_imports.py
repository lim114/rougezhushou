"""Replay checked historical sources with current package locations, without import aliases."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = {p.stem: ".".join(p.relative_to(ROOT).with_suffix("").parts)
           for p in (ROOT / "rouge").rglob("*.py") if p.name != "__init__.py"}


# A few historical modules now have more than one owner. Only redirect
# individual imported names, leaving the historical computation intact.
MOVED = {
    ("run_config", "config_data"): "run_settings",
    ("run_config", "confirmed_config"): "run_settings",
    ("run_config", "difficulty_value"): "run_settings",
    ("battle_preview", "battle_data"): "battle_data",
    ("relic_recognition", "resolve_owned_icons"): "owned_icons",
    ("relic_recognition", "resolve_difficulty_icons"): "owned_icons",
    ("relic_recognition", "difficulty_families"): "owned_icons",
    ("map_recognition", "predict_map"): "map_prediction",
    ("map_recognition", "map_data"): "map_prediction",
    ("relics", "mechanics"): "relic_matching",
    ("player_floor_resources", "record_snapshot"): "floor_resources",
    ("player_floor_resources", "snapshots"): "floor_resources",
    ("player_floor_resources", "snapshot_text"): "floor_resources",
    ("node_events", "content_identity"): "node_identity",
    ("player_compact", "ToolPopover"): "popover",
    ("node_catalog_view", "map_conditions"): "map_conditions",
}


class HistoricalImports(ast.NodeTransformer):
    def visit_ImportFrom(self, node):
        if node.level != 1:
            return node
        imports = []
        for alias in node.names:
            source = MOVED.get((node.module, alias.name), node.module or alias.name)
            target = MODULES.get(source)
            if target is None:
                return node
            parent = target if node.module else target.rpartition(".")[0]
            imports.append(ast.copy_location(ast.ImportFrom(parent, [alias], 0), node))
        return imports


def compile_previous(raw, filename, mode):
    tree = HistoricalImports().visit(ast.parse(raw, filename))
    return compile(tree, filename, mode)
