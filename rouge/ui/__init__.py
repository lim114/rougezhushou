"""Register reference destinations for the app and standalone Qt readers."""
from rouge.ui.chrome.navigation import navigation


# Standalone readers can import Qt pages without loading Windows integrations.
# Resolve the destinations together on the first cross-page request.
def _destinations():
    from rouge.ui.battle_tool_readers import open_position
    from rouge.ui.current_battle_view import CurrentBattleDialog
    from rouge.ui.current_cannot_view import CurrentCannotDialog
    from rouge.ui.current_encounters_view import CurrentEncountersDialog
    from rouge.ui.current_event_battles_view import CurrentEventBattlesDialog
    from rouge.ui.current_lake_view import CurrentLakeDialog
    from rouge.ui.expansion_view import ExpansionUpdatePanel
    from rouge.ui.player_cannot_links import open_battle
    from rouge.ui.player_cannot_links import open_reader
    from rouge.ui.player_map_reader import make_reader
    from rouge.ui.player_reference_links import open_event_battles
    from rouge.ui.player_reference_links import open_event_origins
    from rouge.ui.player_reference_links import open_fixed_map
    from rouge.ui.player_reference_links import open_full_event
    from rouge.ui.player_reference_links import open_material_source
    from rouge.ui.player_reference_links import open_stage

    return {
        "open_position": open_position,
        "open_fixed_map": open_fixed_map,
        "CurrentBattleDialog": CurrentBattleDialog,
        "CurrentCannotDialog": CurrentCannotDialog,
        "CurrentEncountersDialog": CurrentEncountersDialog,
        "CurrentEventBattlesDialog": CurrentEventBattlesDialog,
        "CurrentLakeDialog": CurrentLakeDialog,
        "ExpansionUpdatePanel": ExpansionUpdatePanel,
        "make_reader": make_reader,
        "open_battle": open_battle,
        "open_cannot_reader": open_reader,
        "open_event_battles": open_event_battles,
        "open_event_origins": open_event_origins,
        "open_full_event": open_full_event,
        "open_material_source": open_material_source,
        "open_stage": open_stage,
    }


navigation.register(_destinations)
