"""The existing documented-event routes, shared by workspace and note readers."""

from rouge.data_ref import (
    current_agency,
    current_cave,
    current_encounters,
    current_exit,
    current_lake,
    current_lone_dog,
    current_memory_tree,
    current_peace,
    current_portal,
    current_reconstruction,
    current_resource_events,
    current_rest_travel,
    current_resting,
    current_ritual_reference,
    current_sand_reference,
    current_scout,
    current_shadow,
    current_startup,
    current_unattended_shop,
    current_vine_events,
)
from rouge.ui.event_routes import EVENTS

# Keep the established locator order and each reader's constructor arguments.
READERS = (
    (current_startup.locate, "current_startup_view", (None,)),
    (current_shadow.locate, "current_shadow_view", (None,)),
    (current_resting.locate, "current_resting_view", (None,)),
    (current_reconstruction.locate, "current_reconstruction_view", (None,)),
    (current_peace.locate, "current_peace_view", ("scene_id", "choice_id")),
    (current_scout.locate, "current_scout_view", ("scene_id", "choice_id")),
    (current_portal.locate, "current_portal_view", (None,)),
    (current_agency.locate, "current_agency_view", ("scene_id", "choice_id")),
    (current_exit.locate, "current_exit_view", (None,)),
    (current_memory_tree.locate, "current_memory_tree_view", ("scene_id", "choice_id")),
    (current_lone_dog.locate, "current_lone_dog_view", ("scene_id", "choice_id")),
    (current_cave.locate, "current_cave_view", (None,)),
    (current_vine_events.locate, "current_vine_events_view", ("event_id", "scene_id", "choice_id")),
    (current_rest_travel.locate, "current_rest_travel_view", ("event_id", None)),
    (current_unattended_shop.locate, "current_unattended_shop_view", (None,)),
    (current_resource_events.locate, "current_resource_events_view", ("event_id", "scene_id", "choice_id")),
    (current_lake.locate, "current_lake_view", (None,)),
    (current_encounters.locate, "current_encounters_view", ("event_id", "scene_id", "choice_id")),
    (current_sand_reference.locate, "current_sand_view", ("event_id", "scene_id", "choice_id")),
    (current_ritual_reference.locate, "current_ritual_view", ("event_id", "scene_id", "choice_id")),
)


def reader_plan(category, identity):
    for locate_event, module, fields in READERS:
        target = locate_event(category, identity)
        if target is not None:
            return module, tuple(target if field is None else target[field] for field in fields)
    from rouge.data_ref.documented_event_flows import event_for_scene

    event_id = event_for_scene(identity) if category == "scenes" else None
    if event_id is not None:
        return "documented_event_flow_view", (event_id, identity)
    from rouge.data_ref.box_event_reference import locate

    target = locate(category, identity)
    if target is not None:
        return "box_event_view", (target["scene_id"], target["choice_id"])
    return None


def make_flow_reader(plan, parent=None, *, page_owner=None):
    module, args = plan
    provider = EVENTS[module]
    if page_owner is None:
        dialog = provider.dialog(*args, parent=parent)
        if dialog.panel.result is None:
            dialog.close()
            dialog.deleteLater()
            return None
        return dialog
    panel = provider.panel(*args)
    if panel.result is None:
        panel.deleteLater()
        return None
    from rouge.ui.documented_event_flow_view import event_page

    return event_page(page_owner, "完整事件 · " + panel.result["event"]["title"], panel)
