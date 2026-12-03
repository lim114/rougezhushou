"""Open verified current event panels in standalone or shared reference surfaces."""

from PySide6.QtWidgets import QLabel

from rouge.data_ref import current_node_readers as model
from rouge.ui.event_routes import EVENTS

READERS = {
    "shadow346": EVENTS["current_shadow_view"],
    "resting345": EVENTS["current_resting_view"],
    "reconstruction344": EVENTS["current_reconstruction_view"],
    "peace343": EVENTS["current_peace_view"],
    "scout342": EVENTS["current_scout_view"],
    "portal341": EVENTS["current_portal_view"],
    "agency340": EVENTS["current_agency_view"],
    "exit339": EVENTS["current_exit_view"],
    "memory336": EVENTS["current_memory_tree_view"],
    "dog335": EVENTS["current_lone_dog_view"],
    "cave334": EVENTS["current_cave_view"],
    "vine333": EVENTS["current_vine_events_view"],
    "rest": EVENTS["current_rest_travel_view"],
    "shop": EVENTS["current_unattended_shop_view"],
    "resources": EVENTS["current_resource_events_view"],
    "lake": EVENTS["current_lake_view"],
    "encounters": EVENTS["current_encounters_view"],
    "sand": EVENTS["current_sand_view"],
    "ritual": EVENTS["current_ritual_view"],
    "box": EVENTS["box_event_view"],
}
EVENT_ARGUMENT_READERS = {"vine333", "rest", "resources", "encounters", "sand", "ritual"}


def make_dialog(binding, parent=None, *, historical=False, page_owner=None):
    b = model.recheck(binding)
    if b is None:
        return None
    kind = b["reader"]
    if kind not in READERS:
        return None
    provider = READERS[kind]
    args = (b["current_event_id"],) if kind in EVENT_ARGUMENT_READERS else ()
    if page_owner is None:
        dialog = provider.dialog(*args, parent=parent)
    else:
        from rouge.ui.documented_event_flow_view import event_page

        dialog = event_page(page_owner, b["expected_summary"]["title"] + " · 事件资料", provider.panel(*args))
    if not model.matches_current(b, dialog.panel.result):
        dialog.close()
        dialog.deleteLater()
        return None
    banner = QLabel("历史节点资料" if historical else "节点资料")
    banner.setToolTip(model.NOTICE)
    banner.setWordWrap(True)
    banner.setAccessibleName("当前事件资料的版本与范围")
    dialog.layout().insertWidget(0, banner)
    dialog.node_reference_banner = banner
    dialog.node_reference_binding = b
    return dialog
