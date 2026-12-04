"""Local toolbar destinations share the same verified stage and event identities."""
from rouge.data_ref import current_battle_reference as battles
from rouge.data_ref.knowledge_store import store
from rouge.ui.player_reference_window import ToolPage
from rouge.ui.web_host.documents import DocumentAction, DocumentCard, DocumentPage, DocumentSection
from rouge.ui.web_host.panel import WebPanel


def selected_content(bar):
    state = bar.owner.run.state
    overlay = bar._game_overlay
    if overlay and overlay.current and overlay.card_node is not None:
        graph = overlay.current['graph']
        if overlay.card.binding != (state.get('id'), graph['zone_id'], graph['template_id'], overlay.card_node):
            return None
        node = next((n for n in graph['nodes'] if n['id'] == overlay.card_node), None)
        return (node.get('content') or node.get('remembered_content')) if node else None
    frame = bar.owner.map_overlay_reference
    if frame and frame['captured_at'] >= state.get('started_at', 0):
        obs = frame['observation']
        graph = obs.get('map') or {}
        selected = graph.get('selected_node')
        last = state.get('last_node_content') or {}
        if selected is not None and frame['captured_at'] >= last.get('captured_at', 0):
            node = next((n for n in graph['nodes'] if n['id'] == selected), None)
            if not node:
                return None
            content = node.get('content') or node.get('remembered_content')
            if content:
                return content
            location = dict(zone_id=graph.get('zone_id'), template_id=graph.get('template_id'), node_id=selected)
            return last if last.get('location') == location and all(location.values()) else None
    return state.get('last_node_content')


class BattleDirectory(WebPanel):
    def __init__(self, bar):
        super().__init__()
        self.bar = bar
        self.ids = set()
        self.identity = None

    def refresh_reference(self):
        packet = battles.packet()
        if not packet:
            self.ids.clear()
            self.identity = None
            self.publish(None)
            return False
        if self.identity == packet['identity']:
            return True
        self.identity = packet['identity']
        cards = []
        self.ids.clear()
        for sid, stage in packet['version']['current']['details']['stages'].items():
            if 'levels/' + stage['levelId'].lower() + '.json' not in packet['inputs']['levels']:
                continue
            self.ids.add(sid)
            mode = '紧急' if stage['isElite'] else '领袖' if stage['isBoss'] else '普通'
            cards.append(DocumentCard(stage['name'], mode, actions=(DocumentAction(sid, '查看作战'),)))
        self.publish(DocumentPage('关卡目录', (DocumentSection('stages', '选择关卡与版本', tuple(cards)),)))
        return True

    def activate(self, key):
        return self.open_stage(key) if self.document and self.document.allows(key) else False

    def open_stage(self, sid, enemy=None):
        from rouge.ui.player_map_reader import make_reader
        bar = self.bar
        host = bar.reference_window
        role = ('toolbar-battle', sid)
        opened = host.open_reference(
            self, role, lambda: (self.identity, sid) if sid in self.ids else None,
            lambda owner: make_reader('battle', {'id': sid}, self, page_owner=owner),
            verify=lambda panel: panel.set_run_context(bar.owner.run.state) is not False)
        if opened and enemy is not None:
            return host.pages.currentWidget().panel.focus_enemy(enemy)
        return opened


def directory_page(bar, title, panel):
    page = ToolPage(title, panel, bar)
    page.panel = panel
    page.prepare = panel.refresh_reference
    return page


def open_event(bar, candidate=None):
    from rouge.data_ref import current_event_directory as events
    from rouge.ui.current_event_directory_view import make_event_dialog
    from rouge.ui.player_recent_scene import event_candidates
    page = bar.event_directory
    overlay = bar._game_overlay
    if candidate is None and overlay and overlay.card_node:
        candidate = overlay.card.chosen
    if candidate is None and overlay and overlay.reading_event and not overlay.card_node:
        binding,reference,previous=overlay.reading_event
        frame=bar.owner.map_overlay_reference or {}
        graph=frame.get('observation',{}).get('map') or {}
        if frame.get('captured_at')==reference and (bar.owner.run.state['id'],graph.get('zone_id'),graph.get('template_id'))==binding[:3] and graph.get('selected_node') in (None,binding[3]):
            candidate=previous
    content = dict(kind='event',title=candidate[1]) if candidate else selected_content(bar)
    if not content or content.get('kind') != 'event':
        return bar.present(page)
    scenes = content.get('scene_candidates') or []
    if len(scenes) > 1:
        return bar.present(page)
    scene = scenes[0] if scenes else content.get('event_id')
    matches = event_candidates(dict(content, event_id=scene)) if scene else event_candidates(content)
    if candidate:
        matches = [r for r in matches if any(g['id']==candidate[0] for g in r['catalogue_groups'])]
    if len(matches) == 1:
        row = matches[0]
        target = events.event_target(row, None)
        selected = scene if scene in row['event']['scene_ids'] else target['scene_id']

        def create(owner):
            reader = make_event_dialog(target, page.panel, page_owner=owner)
            if reader and selected != target['scene_id'] and not reader.panel.select_scene(selected, None):
                reader.close()
                return None
            return reader

        if bar.reference_window.open_reference(
                page.panel, ('toolbar-event', selected),
                lambda: events.resolve(events.reference(row['id'])), create):
            return True
    return bar.present(page)


def confirmed_battle(bar):
    content = selected_content(bar) or {}
    sid = content.get('stage_id') or content.get('variant_id')
    if content.get('variant_id') and content['variant_id'] != sid:
        return None
    if content.get('kind') != 'battle' or not sid:
        bar.battle_cache = None
        return None
    db = store()
    if db.refresh_reference() is None:
        bar.battle_cache = None
        return None
    key = (bar.owner.run.state.get('id'), sid, db.identity)
    if not bar.battle_cache or bar.battle_cache[0] != key:
        bar.battle_cache = key, battles.stage_reference(sid)
    result = bar.battle_cache[1]
    return result if result and content.get('title') in (None, '', result['name']) else None
