"""Exercise event navigation through the published document and real browser."""

from PySide6.QtWidgets import QApplication, QComboBox, QSpinBox

from tests.test_web_reference_host import js, wait


def dispose(widget):
    from PySide6.QtCore import QCoreApplication, QEvent

    widget.close()
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def actions(panel, prefix=""):
    if panel.document is None:
        return ()
    return tuple(
        a
        for section in panel.document.sections
        for card in section.cards
        for a in card.actions
        if a.key.startswith(prefix)
    )


def text(panel, technical=False):
    if panel.document is None:
        return ""
    return panel.document.sections[-1 if technical else 1].cards[-1 if technical else 0].text


def pictures(panel):
    return panel.document.sections[1].cards[1:] if panel.document else ()


def check_refresh(panel, refresh=None):
    app = QApplication.instance()
    host = panel.window().web_host
    page = host.local_page

    def state():
        return (
            panel.scene_id,
            panel.choice_id,
            panel.document,
            panel.reading.copy(),
            [c.currentData() for c in panel.findChildren(QComboBox)],
            [c.value() for c in panel.findChildren(QSpinBox)],
        )

    def refresh_and_compare():
        before = state()
        if refresh is not None:
            refresh()
        else:
            assert panel.refresh_reference()
        app.processEvents()
        assert state() == before

    if host.bridge.route is not panel:
        # A related stage/material occupies the sole view. Its parent keeps its own history entry.
        assert panel.reading["scroll"] > 0
        refresh_and_compare()
        return
    wait(
        app,
        lambda: js(
            app,
            page,
            f"typeof revision!=='undefined' && revision==='{host.bridge.revision}' && !!document.querySelector('details') && Array.from(document.images).every(i=>i.complete)",
        ),
    )
    js(
        app,
        page,
        """window.doneLayout=false;
        Promise.allSettled([document.fonts.ready,...Array.from(document.images,i=>i.decode())])
            .then(()=>window.doneLayout=true);""",
    )
    wait(app, lambda: js(app, page, "window.doneLayout"))
    for expanded in (False, True):
        selected = js(
            app,
            page,
            """(() => {
            const details=document.querySelector('details');
            details.open=%s;
            const element=details.open ? details.querySelector('p') : document.querySelectorAll('section')[1].querySelector('p');
            const node=document.createTreeWalker(element,NodeFilter.SHOW_TEXT).nextNode();
            const selection=getSelection();
            selection.removeAllRanges();
            const range=document.createRange();
            range.setStart(node,0);
            range.setEnd(node,Math.min(16,node.length));
            selection.addRange(range);
            window.scrollTo(0,100);
            return selection.toString();
        })()"""
            % ("true" if expanded else "false"),
        )
        assert selected
        wait(
            app,
            lambda: bool(panel.reading["expanded"]) == expanded
            and panel.reading["scroll"] > 0
            and panel.reading.get("selection")
            and panel.reading["selection"][1] == selected
            and js(app, page, "window.scrollY") == panel.reading["scroll"],
        )
        refresh_and_compare()
        assert js(app, page, "getSelection().toString()") == selected
        assert js(app, page, "window.scrollY") == panel.reading["scroll"]
