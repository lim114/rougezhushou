"""Exercise real Chromium, including teardown, without contacting an external site."""
import time

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete, isValid

from rouge.ui.web_host import ensure_rouge_scheme_registered
from rouge.ui.web_host.documents import DocumentAction, DocumentCard, DocumentPage, DocumentSection
from rouge.ui.web_host.host import WebReferenceHost
from rouge.ui.web_host.panel import WebPanel
from rouge.ui.web_host.scheme import asset_path


@pytest.fixture(scope="session")
def app():
    ensure_rouge_scheme_registered()
    application = QApplication.instance() or QApplication([])
    yield application
    host = WebReferenceHost.instance
    if host is not None:
        # QApplication teardown does not emit aboutToQuit when pytest only
        # pumps events. Release the test pages before Qt releases their profiles.
        pages = (host.local_page, *host.external.values())
        profiles = (host.local_profile, host.external_profile)
        host.shutdown()
        delete(host)
        application.processEvents()
        assert all(not isValid(page) for page in pages)
        assert all(not isValid(profile) for profile in profiles)


def wait(app, predicate):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(.01)
    pytest.fail("reader did not reach expected state")


def js(app, page, script):
    out = []
    page.runJavaScript(script, out.append)
    wait(app, lambda: out)
    return out[0]


def test_public_image_boundary(tmp_path, monkeypatch):
    from rouge.ui.web_host import scheme
    monkeypatch.setattr(scheme, "DATA", tmp_path)
    (tmp_path / "map-art").mkdir()
    image = tmp_path / "map-art/a.png"
    image.write_bytes(b"image")
    assert asset_path("/map-art/a.png") == image
    for path in ("/../a.png", "/map-art/../a.png", "/map-art/..\\a.png", "/map-art/%2e%2e%2fa.png",
                 "/map-art/a.json", "/private/a.png", "/map-art/C:a.png"):
        assert asset_path(path) is None


def test_one_view_two_profiles_and_reading(app):
    window = QWidget()
    host = window.web_host = WebReferenceHost.instance or WebReferenceHost(window)
    local = WebPanel(window)
    external = WebPanel(window)
    external.hide()
    external.external = True
    external.result = {"url": "about:blank"}
    external.bind = lambda page: None
    clicks = []
    local.activate = clicks.append
    doc = DocumentPage("事件", (DocumentSection("source", "来源", (
        DocumentCard("酒神", "<b>原文</b>", actions=(DocumentAction("read","阅读"),)),
        DocumentCard("望")), True),))
    local.publish(doc)
    host.mount(local)
    page = host.local_page
    view = host.web_view
    window.show()
    try:
        wait(app, lambda: js(app,page,"document.querySelectorAll('article').length") == 2)
        assert js(app,page,"document.querySelector('article p').textContent") == "<b>原文</b>"
        assert not page.acceptNavigationRequest(QUrl("https://example.org"), None, True)
        assert host.local_profile.isOffTheRecord() and host.external_profile.isOffTheRecord()
        assert page.webChannel() is host.channel
        js(app,page,"document.querySelector('details').open=true;search.value='酒神';search.dispatchEvent(new Event('input'));document.querySelector('article button').click();true")
        wait(app,lambda: clicks == ["read"] and local.reading["expanded"] == ["source"])
        revision = str(host.bridge.revision)
        host.mount(external)
        assert host.web_view is view and view.page().webChannel() is None
        assert view.page().profile() is host.external_profile
        assert not view.page().acceptNavigationRequest(QUrl("rouge://app/"), None, True)
        assert host.external_profile.urlSchemeHandler(b"rouge") is None
        assert "rougezhushou/0.70" in host.external_profile.httpUserAgent()
        host.mount(local)
        host.bridge.activate(revision,"read")
        host.bridge.activate(str(host.bridge.revision),"other")
        assert clicks == ["read"]
        wait(app,lambda: js(app,page,"search.value==='酒神' && !!document.querySelector('details[open]') && document.querySelectorAll('article:not([hidden])').length===1"))
        local.publish(None)
        wait(app,lambda: js(app,page,"document.querySelector('main').childElementCount===0"))
        host.release(external)
    finally:
        delete(window)
        app.processEvents()


def test_invalid_nested_source_discards_chain_and_restores_parent(app):
    from rouge.ui.player_reference_window import ReferenceWindow, ToolPage
    from PySide6.QtWidgets import QVBoxLayout

    owner = QWidget()
    window = owner.reference_window = ReferenceWindow(owner)
    owner.present = window.present
    context = ["verified"]
    document = DocumentPage("资料", (DocumentSection("s", "名称", (DocumentCard("内容"),)),))

    def create(owner):
        panel = WebPanel()
        panel.refresh_reference = lambda: panel.document is not None
        panel.publish(document)
        page = ToolPage("资料", panel, owner)
        page.panel = panel
        return page

    parent = QWidget()
    nested = WebPanel()
    QVBoxLayout(parent).addWidget(nested)
    nested.publish(document)
    root = ToolPage("根", parent, owner)
    root.panel = parent
    try:
        assert window.present(root)
        assert window.open_reference(nested, "event", lambda: context[0], create)
        child = window.pages.currentWidget()
        assert window.open_reference(child.panel, "stage", lambda: "stage", create)
        window.navigate(1)
        assert window.pages.currentWidget() is child
        window.navigate(2)
        assert window.web_host.web_view.parentWidget() is window.pages.currentWidget().panel
        nested.publish(None)
        assert window.pages.currentWidget() is root
        assert window.history == [root] and not window.linked_pages
        assert window.web_host.bridge.document is None
        nested.publish(document)
        assert window.open_reference(nested, "event", lambda: context[0], create)
        context[0] = None
        assert not window.open_reference(nested, "event", lambda: None, create)
        assert window.pages.currentWidget() is root and not window.linked_pages
    finally:
        delete(owner)
        app.processEvents()


def test_shared_view_survives_destroying_a_nested_tab(app):
    from PySide6.QtWidgets import QStackedWidget
    window = QStackedWidget()
    a, b = WebPanel(), WebPanel()
    for panel in (a, b):
        panel.publish(DocumentPage("资料", ()))
        window.addWidget(panel)
    window.show()
    app.processEvents()
    view = window.web_host.web_view
    window.setCurrentWidget(b)
    assert view.parentWidget() is b
    delete(b)
    app.processEvents()
    assert view.parentWidget() is a
    delete(window)
    app.processEvents()

def test_registered_flags_and_verified_bytes(app, tmp_path, monkeypatch):
    from hashlib import sha256
    from PySide6.QtCore import QObject
    from PySide6.QtWebEngineCore import QWebEngineUrlScheme as Scheme, QWebEngineUrlRequestJob
    from rouge.ui.web_host import scheme

    ensure_rouge_scheme_registered()
    flags = Scheme.Flag
    required = flags.SecureScheme | flags.LocalAccessAllowed | flags.CorsEnabled | flags.FetchApiAllowed
    assert Scheme.schemeByName(b"rouge").flags() & required == required

    class Request(QObject):
        def requestMethod(self):
            return b"GET"

        def requestUrl(self):
            return self.url

        def fail(self, error):
            self.result = error

        def reply(self, mime, device):
            self.result = (mime, bytes(device.readAll()))

    monkeypatch.setattr(scheme, "DATA", tmp_path)
    folder = tmp_path / "map-art"
    folder.mkdir()
    path = folder / "a.png"
    path.write_bytes(b"original")
    job = Request()
    handler = scheme.RougeSchemeHandler()
    job.url = QUrl("rouge://asset/map-art/a.png?sha256=" + sha256(b"original").hexdigest())
    handler.requestStarted(job)
    assert job.result == (b"image/png", b"original")
    path.write_bytes(b"changed")
    handler.requestStarted(job)
    assert job.result == QWebEngineUrlRequestJob.Error.RequestDenied
    monkeypatch.setattr(type(path), "resolve", lambda self: tmp_path / "outside.png")
    assert asset_path("/map-art/a.png") is None


def test_switch_between_visible_readers_reuses_browser(app, monkeypatch):
    first, second = WebPanel(), WebPanel()
    try:
        for panel in (first, second):
            panel.publish(DocumentPage(str(id(panel)), ()))
            panel.show()
        host = first.web_host
        assert host is second.web_host
        for panel in (first, second, first):
            # The reader follows Qt's active window. Do not make this depend
            # on Windows granting foreground focus to the test process.
            monkeypatch.setattr(QApplication, 'activeWindow', lambda: panel)
            host.follow_window()
            assert host.active is panel
            assert host.web_view.parentWidget() is panel
            assert host.bridge.document is panel.document
    finally:
        delete(second)
        delete(first)
        app.processEvents()


def test_standalone_external_close_then_reopen(app):
    from rouge.ui.tomimi_view import open_reference

    owner = QWidget()
    owner.tomimi_dialog = None
    target = {"url": "about:blank", "name": "公开网页"}
    try:
        assert open_reference(owner, target)
        first = owner.tomimi_dialog
        app.processEvents()
        host = first.web_host
        assert host.web_view.page().profile() is host.external_profile
        first.close()
        assert first.panel.result is None
        assert id(first.panel) not in host.external
        assert open_reference(owner, target)
        app.processEvents()
        assert owner.tomimi_dialog is not first
        assert host.web_view.page() is owner.tomimi_dialog.panel.web
        owner.tomimi_dialog.close()
    finally:
        delete(owner)
        app.processEvents()
