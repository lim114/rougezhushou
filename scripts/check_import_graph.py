"""Check all production imports, including nested imports and reader dispatch tables."""
import ast
import graphlib
from importlib.util import resolve_name
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def dispatch(module, tree):
    """Mirror the eight catalogues whose keys are chosen by the player."""
    tables = {node.targets[0].id: node.value for node in tree.body
              if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    name = module.rsplit('.', 1)[-1]
    if name == 'skill_data_cost_consensus_reference':
        for filename, _ in ast.literal_eval(tables['DEPENDENCY_CORES']).values():
            yield 'rouge.data_ref.' + Path(filename).stem
    elif name == 'sp_recovery_attribute_reference':
        # Include the historical source checks, even while the partition is disabled.
        loader = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_modules')
        loop = next(n for n in loader.body if isinstance(n, ast.For))
        for _, filename in ast.literal_eval(loop.iter):
            yield 'rouge.data_ref.' + Path(filename).stem
    elif name == 'battle_enemy_readers':
        for entry in tables['_READERS'].values:
            provider = ast.literal_eval(entry.args[0])
            yield 'rouge.data_ref.' + provider
            yield 'rouge.ui.' + provider.removesuffix('_reference') + '_view'
    elif name == 'battle_tool_readers':
        for key in ('TOOLS', 'POSITIONS'):
            for entry in ast.literal_eval(tables[key]).values():
                yield 'rouge.ui.' + entry[0]
    elif name == 'documented_readers':
        for provider, _, _ in ast.literal_eval(tables['READERS']):
            yield 'rouge.data_ref.' + provider
            yield 'rouge.ui.' + provider.removesuffix('_reference') + '_view'
        yield 'rouge.ui.documented_event_flow_view'
        yield 'rouge.ui.box_event_view'
    elif name in ('current_node_readers_view', 'current_event_directory_view'):
        if name == 'current_event_directory_view':
            yield 'rouge.ui.documented_event_flow_view'
            sibling = ROOT / 'rouge/ui/current_node_readers_view.py'
            table = next(n.value for n in ast.parse(sibling.read_bytes()).body
                         if isinstance(n, ast.Assign) and n.targets[0].id == 'READERS')
        else:
            table = tables['READERS']
        for entry in ast.literal_eval(table).values():
            yield 'rouge.ui.' + entry[0]
    elif name in ('current_node_readers', 'current_event_directory', 'current_named_reward_origins'):
        key = 'PROVIDER_MODULES' if name == 'current_named_reward_origins' else 'PROVIDERS'
        for provider in ast.literal_eval(tables[key]).values():
            yield 'rouge.data_ref.' + provider
        if name == 'current_node_readers':
            source = ROOT / 'rouge/data_ref/documented_binding.py'
            groups = next(n.value for n in ast.parse(source.read_bytes()).body
                          if isinstance(n, ast.Assign) and n.targets[0].id == '_DOCUMENTED_GROUPS')
            for entry in ast.literal_eval(groups).values():
                yield 'rouge.data_ref.' + entry[0]


def import_graph():
    paths = {'.'.join(p.relative_to(ROOT).with_suffix('').parts).removesuffix('.__init__'): p
             for p in (ROOT / 'rouge').rglob('*.py')}
    graph = {}
    for module, path in paths.items():
        tree = ast.parse(path.read_bytes(), filename=str(path))
        package = module if path.name == '__init__.py' else module.rpartition('.')[0]
        targets = set(dispatch(module, tree))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                targets.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = resolve_name('.' * node.level + (node.module or ''), package)
                for alias in node.names:
                    child = base + '.' + alias.name
                    targets.add(child if child in paths else base)
        graph[module] = {name for name in targets if name == 'rouge' or name.startswith('rouge.')}
        missing = graph[module] - paths.keys()
        if missing:
            raise ValueError(f'{module} imports missing modules {sorted(missing)}')
    return graph


if __name__ == '__main__':
    graph = import_graph()
    tuple(graphlib.TopologicalSorter(graph).static_order())
    print(f'{len(graph)} modules, {sum(map(len, graph.values()))} edges, no import cycles')
