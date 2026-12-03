"""Check the real public catalogues and their shared reader without launching a game."""

import pytest
from shiboken6 import delete
from PySide6.QtWidgets import QApplication
from rouge.ui.catalog_document import CatalogDocument
from rouge.ui.web_host.documents import DocumentPage
from rouge.ui.current_bank_view import CurrentBankItemPanel
from rouge.ui.current_bank_view import CurrentBankPanel
from rouge.ui.current_cannot_view import CurrentCannotPanel
from rouge.ui.current_critical_reward_origins_view import CurrentCriticalRewardPanel
from rouge.ui.current_event_item_uses_view import CurrentEventItemUsesPanel
from rouge.ui.current_event_resources_view import CurrentEventResourcesPanel
from rouge.ui.current_exchange_view import CurrentExchangePanel
from rouge.ui.current_initial_recruit_view import CurrentInitialRecruitPanel
from rouge.ui.current_legacy_view import CurrentLegacyPanel
from rouge.ui.current_non_event_origins_view import CurrentNonEventOriginsPanel
from rouge.ui.current_portal_rules_view import CurrentPortalRulesPanel
from rouge.ui.current_real_domain_view import CurrentRealDomainPanel
from rouge.ui.current_recruit_tickets_view import CurrentRecruitTicketsPanel
from rouge.ui.current_region_view import CurrentRegionPanel
from rouge.ui.current_reward_origins_view import CurrentRewardOriginsPanel
from rouge.ui.current_reward_view import CurrentRewardPanel
from rouge.ui.current_settlement_modes_view import CurrentSettlementModesPanel
from rouge.ui.current_settlement_view import CurrentSettlementPanel
from rouge.ui.current_terrain_directory_view import CurrentTerrainDirectoryPanel
from rouge.ui.current_upgrade_tickets_view import CurrentUpgradeTicketsPanel


@pytest.mark.parametrize(
    "factory,args",
    [
        (CurrentBankItemPanel, ()),
        (CurrentBankPanel, ()),
        (CurrentCannotPanel, ()),
        (CurrentCriticalRewardPanel, ("rogue_6_relic_final_7",)),
        (CurrentEventItemUsesPanel, ()),
        (CurrentEventResourcesPanel, ()),
        (CurrentExchangePanel, ()),
        (CurrentInitialRecruitPanel, ()),
        (CurrentLegacyPanel, ()),
        (CurrentNonEventOriginsPanel, ()),
        (CurrentPortalRulesPanel, ()),
        (CurrentRealDomainPanel, ()),
        (CurrentRecruitTicketsPanel, ()),
        (CurrentRegionPanel, ()),
        (CurrentRewardOriginsPanel, ("relics", "rogue_6_relic_cargo_13")),
        (CurrentRewardPanel, ("ro6_n_2_6",)),
        (CurrentSettlementModesPanel, ("ro6_n_1_2",)),
        (CurrentSettlementPanel, ("ro6_n_1_2",)),
        (CurrentTerrainDirectoryPanel, ()),
        (CurrentUpgradeTicketsPanel, ()),
    ],
)
def test_catalogue_document(factory, args):
    app = QApplication.instance() or QApplication([])
    panel = factory(*args)
    readers = panel.findChildren(CatalogDocument)
    assert readers
    assert (
        panel.reference
        if isinstance(panel, CurrentTerrainDirectoryPanel)
        else panel.result
    ) is not None
    for reader in readers:
        assert isinstance(reader.document, DocumentPage)
        assert reader.document.sections
        reader.reading.update(query="资料", scroll=31, expanded=["source"])
    before = [(r.document, dict(r.reading)) for r in readers]
    panel.refresh_reference()
    assert [(r.document, r.reading) for r in readers] == before
    panel.close()
    delete(panel)
    app.processEvents()


def test_exchange_browser_preserves_reading_across_tabs_and_clears_stale_source():
    from tests.test_web_reference_host import js, wait

    app = QApplication.instance() or QApplication([])
    panel = CurrentExchangePanel()
    panel.resize(620, 560)
    panel.show()
    try:
        assert panel.item_id is None and panel.group_id is None
        panel.items.setCurrentRow(0)
        host = panel.web_host
        view = host.web_view
        page = host.local_page
        wait(app, lambda: js(app, page, "!!document.querySelector('details')"))
        js(
            app,
            page,
            "document.querySelector('details').open=true; window.scrollTo(0,40); true",
        )
        wait(
            app,
            lambda: panel.item_reader.reading["scroll"] > 0
            and "source" in panel.item_reader.reading["expanded"],
        )
        selected = js(
            app,
            page,
            """
            (() => {
                const node = document.querySelector('details p').firstChild;
                window.getSelection().setBaseAndExtent(node, 3, node, 21);
                return window.getSelection().toString();
            })()
        """,
        )
        assert selected
        wait(app, lambda: panel.item_reader.reading.get("selection"))
        scroll = panel.item_reader.reading["scroll"]
        panel.tabs.setCurrentIndex(1)
        wait(app, lambda: host.bridge.route is panel.doc_reader)
        assert panel.group_id is None
        panel.tabs.setCurrentIndex(0)
        assert panel.refresh_reference()
        wait(
            app,
            lambda: js(
                app, page, "!!document.querySelector('details[open]') && window.scrollY"
            )
            == scroll,
        )
        wait(app, lambda: js(app, page, "window.getSelection().toString()") == selected)
        assert host.web_view is view
        assert panel.refresh_reference(source=None) is False
        assert panel.item_reader.document is None and panel.doc_reader.document is None
        wait(
            app,
            lambda: js(
                app, page, "document.querySelector('main').childElementCount === 0"
            ),
        )
    finally:
        panel.close()
        delete(panel)
        app.processEvents()
