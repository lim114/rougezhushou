"""Source-bound tool and position readers within the shared reference window."""
from rouge.ui.current_spawn_candidates_view import CurrentSpawnCandidatesPanel
from rouge.ui.current_enemy_spawns_view import CurrentEnemySpawnsPanel
from rouge.ui.current_stage_objects_view import CurrentStageObjectsPanel
from rouge.ui.current_route_itinerary_view import CurrentRouteItineraryPanel
from rouge.ui.current_map_position_view import CurrentMapPositionPanel
from rouge.ui.current_action_positions_view import CurrentActionPositionsPanel
from rouge.ui.current_stage_objects_view import CurrentObjectPositionPanel
from rouge.ui.current_route_itinerary_view import CurrentRouteStepPositionPanel
from rouge.ui.player_reference_window import ReferenceWindow, ToolPage
from rouge.ui.chrome.reference_style import REFERENCE_STYLE


TOOLS = {
    'spawn_candidates': (CurrentSpawnCandidatesPanel, '出怪候选与关联记录', '_spawn_action_selected'),
    'enemy_spawns': (CurrentEnemySpawnsPanel, '所选敌人的出怪记录', '_enemy_spawns_action_selected'),
    'stage_objects': (CurrentStageObjectsPanel, '本关物件与机关', '_stage_objects_action_selected'),
    'route_itinerary': (CurrentRouteItineraryPanel, '敌人行程与停留条件', '_route_itinerary_action_selected'),
}
POSITIONS = {
    'map': (CurrentMapPositionPanel, '固定地图 · 地形与格子'),
    'action': (CurrentActionPositionsPanel, '出怪与装置 · 地图位置'),
    'object': (CurrentObjectPositionPanel, '物件 · 地图位置'),
    'route': (CurrentRouteStepPositionPanel, '行程环节 · 地图位置'),
}


def open_tool(parent, name):
    host = parent.window()
    if not isinstance(host, ReferenceWindow):
        return None
    panel_type, title, action_handler = TOOLS[name]
    args = (parent.stage_id, parent.enemy_key) if name == 'enemy_spawns' else (parent.stage_id,)
    def context():
        if parent.result is None:
            return None
        return (parent.result['source_identity'], parent.stage_id,
                parent.enemy_key if name == 'enemy_spawns' else None)
    def qualified(reader):
        return reader.result is not None and reader.result['battle_source_identity'] == parent.result['source_identity']
    def create(owner):
        reader = panel_type(*args)
        if not qualified(reader):
            reader.deleteLater()
            return None
        page = ToolPage(title, reader, owner, object_name='mapReferenceWindow', extra_style=REFERENCE_STYLE)
        page.panel = reader
        page.resize(760, 600)
        def follow(key, *, position=False):
            if not getattr(parent, action_handler)(key, reader=reader):
                return False
            if position:
                return open_position(reader, 'action', (parent.stage_id, key))
            return owner.present(page.source_parent)
        reader.actionSelected.connect(follow)
        if name in ('spawn_candidates', 'enemy_spawns'):
            reader.actionPositionRequested.connect(lambda key: follow(key, position=True))
        return page
    return host.open_reference(parent, ('battle-tool', name), context, create, verify=qualified)


def open_position(parent, kind, args, *, context=None, initial_reference=...):
    host = parent.window()
    if not isinstance(host, ReferenceWindow):
        return None
    panel_type, title = POSITIONS[kind]
    def selected_context():
        return (parent.result['source_identity'], parent._view_key) if parent.result else None
    def create(owner):
        options={} if initial_reference is ... else {'initial_reference':initial_reference}
        reader = panel_type(*args,**options)
        if reader.result is None:
            reader.deleteLater()
            return None
        label=title
        if kind in('map','action'):
            grid=reader.result if kind=='map'else reader.result['grid']
            label=grid['stage_name']+(' · 紧急'if grid['is_elite']else'')+' · '+title
        page = ToolPage(label, reader, owner, object_name='mapReferenceWindow', extra_style=REFERENCE_STYLE)
        page.panel = reader
        page.resize(960, 640)
        return page
    return host.open_reference(parent, ('battle-position', kind), context or selected_context, create)
