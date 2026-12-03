"""Open only a revalidated acquisition's exact existing reader and target."""
from rouge.data_ref import current_named_reward_origins as model
def make_event_dialog(row,parent=None):
    fresh=model.reference('relics',row['item_id'])
    if fresh is None or row not in fresh['rows']:return None
    return _dialog_from_verified_row(row,parent)

def _dialog_from_verified_row(row,parent=None):
    """Dispatch a row from the caller's current verified source snapshot."""
    target=row['target'];reader=row['reader_key']
    if reader=='resources':
        from rouge.ui.current_resource_events_view import CurrentResourceEventsDialog
        return CurrentResourceEventsDialog(target['event_id'],target['scene_id'],target['choice_id'],parent)
    if reader=='encounters':
        from rouge.ui.current_encounters_view import CurrentEncountersDialog
        return CurrentEncountersDialog(target['event_id'],target['scene_id'],target['choice_id'],parent)
    if reader=='peace':
        from rouge.ui.current_peace_view import CurrentPeaceDialog
        return CurrentPeaceDialog(target['scene_id'],target['choice_id'],parent)
    if reader=='ritual':
        from rouge.ui.current_ritual_view import CurrentRitualDialog
        return CurrentRitualDialog(target['event_id'],target['scene_id'],target['choice_id'],parent)
    if reader=='reconstruction':
        from rouge.ui.current_reconstruction_view import CurrentReconstructionDialog
        return CurrentReconstructionDialog(target,parent)
    if reader=='resting':
        from rouge.ui.current_resting_view import CurrentRestingDialog
        return CurrentRestingDialog(target,parent)
    if reader=='shadow':
        from rouge.ui.current_shadow_view import CurrentShadowDialog
        return CurrentShadowDialog(target,parent)
    raise ValueError('不支持的奖励资料类型：'+reader)
