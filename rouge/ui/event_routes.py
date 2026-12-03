"""Explicit event destinations shared by node, archive and note navigation."""

from typing import NamedTuple

from PySide6.QtWidgets import QDialog, QWidget

from rouge.ui.box_event_view import BoxEventDialog, BoxEventPanel
from rouge.ui.current_agency_view import CurrentAgencyDialog, CurrentAgencyPanel
from rouge.ui.current_cave_view import CurrentCaveDialog, CurrentCavePanel
from rouge.ui.current_encounters_view import (
    CurrentEncountersDialog,
    CurrentEncountersPanel,
)
from rouge.ui.current_exit_view import CurrentExitDialog, CurrentExitPanel
from rouge.ui.current_lake_view import CurrentLakeDialog, CurrentLakePanel
from rouge.ui.current_lone_dog_view import CurrentLoneDogDialog, CurrentLoneDogPanel
from rouge.ui.current_memory_tree_view import (
    CurrentMemoryTreeDialog,
    CurrentMemoryTreePanel,
)
from rouge.ui.current_peace_view import CurrentPeaceDialog, CurrentPeacePanel
from rouge.ui.current_portal_view import CurrentPortalDialog, CurrentPortalPanel
from rouge.ui.current_reconstruction_view import (
    CurrentReconstructionDialog,
    CurrentReconstructionPanel,
)
from rouge.ui.current_resource_events_view import (
    CurrentResourceEventsDialog,
    CurrentResourceEventsPanel,
)
from rouge.ui.current_rest_travel_view import (
    CurrentRestTravelDialog,
    CurrentRestTravelPanel,
)
from rouge.ui.current_resting_view import CurrentRestingDialog, CurrentRestingPanel
from rouge.ui.current_ritual_view import CurrentRitualDialog, CurrentRitualPanel
from rouge.ui.current_sand_view import CurrentSandDialog, CurrentSandPanel
from rouge.ui.current_scout_view import CurrentScoutDialog, CurrentScoutPanel
from rouge.ui.current_shadow_view import CurrentShadowDialog, CurrentShadowPanel
from rouge.ui.current_startup_view import CurrentStartupDialog, CurrentStartupPanel
from rouge.ui.current_unattended_shop_view import (
    CurrentUnattendedShopDialog,
    CurrentUnattendedShopPanel,
)
from rouge.ui.current_vine_events_view import (
    CurrentVineEventsDialog,
    CurrentVineEventsPanel,
)
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowDialog,
    DocumentedEventFlowPanel,
)


class EventReader(NamedTuple):
    dialog: type[QDialog]
    panel: type[QWidget]


EVENTS: dict[str, EventReader] = {
    "box_event_view": EventReader(BoxEventDialog, BoxEventPanel),
    "current_agency_view": EventReader(CurrentAgencyDialog, CurrentAgencyPanel),
    "current_cave_view": EventReader(CurrentCaveDialog, CurrentCavePanel),
    "current_encounters_view": EventReader(CurrentEncountersDialog, CurrentEncountersPanel),
    "current_exit_view": EventReader(CurrentExitDialog, CurrentExitPanel),
    "current_lake_view": EventReader(CurrentLakeDialog, CurrentLakePanel),
    "current_lone_dog_view": EventReader(CurrentLoneDogDialog, CurrentLoneDogPanel),
    "current_memory_tree_view": EventReader(CurrentMemoryTreeDialog, CurrentMemoryTreePanel),
    "current_peace_view": EventReader(CurrentPeaceDialog, CurrentPeacePanel),
    "current_portal_view": EventReader(CurrentPortalDialog, CurrentPortalPanel),
    "current_reconstruction_view": EventReader(CurrentReconstructionDialog, CurrentReconstructionPanel),
    "current_resource_events_view": EventReader(CurrentResourceEventsDialog, CurrentResourceEventsPanel),
    "current_rest_travel_view": EventReader(CurrentRestTravelDialog, CurrentRestTravelPanel),
    "current_resting_view": EventReader(CurrentRestingDialog, CurrentRestingPanel),
    "current_ritual_view": EventReader(CurrentRitualDialog, CurrentRitualPanel),
    "current_sand_view": EventReader(CurrentSandDialog, CurrentSandPanel),
    "current_scout_view": EventReader(CurrentScoutDialog, CurrentScoutPanel),
    "current_shadow_view": EventReader(CurrentShadowDialog, CurrentShadowPanel),
    "current_startup_view": EventReader(CurrentStartupDialog, CurrentStartupPanel),
    "current_unattended_shop_view": EventReader(CurrentUnattendedShopDialog, CurrentUnattendedShopPanel),
    "current_vine_events_view": EventReader(CurrentVineEventsDialog, CurrentVineEventsPanel),
    "documented_event_flow_view": EventReader(DocumentedEventFlowDialog, DocumentedEventFlowPanel),
}
