"""One shared view follows the visible reader. Only the bundled reader has a channel."""
import atexit
import json
from weakref import ref

import msgspec
from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import delete

from .scheme import ExternalPage, LocalPage, RougeSchemeHandler


class ReaderBridge(QObject):
    changed = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.route = None
        self.document = None
        self.revision = 0

    def display(self, route, document):
        if route is self.route and document == self.document:
            return
        focus = document.focus if (document and route is self.route and
                                    (not self.document or document.focus != self.document.focus)) else ""
        self.revision += 1
        self.route, self.document = route, document
        self.send(focus)

    @Slot()
    def ready(self):
        self.send("")

    def send(self, focus):
        state = self.route.reading if self.route else dict(query="", scroll=0, expanded=[])
        self.changed.emit(msgspec.json.encode(dict(revision=str(self.revision), state=state,
                                                  page=self.document, focus=focus)).decode())

    @Slot(str, str)
    def remember(self, revision, raw):
        if self.route and revision == str(self.revision):
            self.route.reading = json.loads(raw)

    @Slot(str, str)
    def activate(self, revision, key):
        if self.document and revision == str(self.revision) and self.document.allows(key):
            self.route.activate(key)

    @Slot(str, str, str, result=str)
    def request(self, revision, key, raw):
        if self.document and self.document.interaction and revision == str(self.revision):
            result = self.route.request(key, raw)
            return msgspec.json.encode(result).decode()
        return "null"


class WebReferenceHost(QObject):
    instance = None

    @classmethod
    def shared(cls, window):
        return cls.instance or cls(window)

    def __init__(self, window):
        super().__init__(QApplication.instance())
        WebReferenceHost.instance = self
        self.readers = {}
        self.active = None
        self.parking = QWidget()
        self.web_view = QWebEngineView(self.parking)
        self.web_view.hide()
        self.local_profile = QWebEngineProfile(self)
        self.external_profile = QWebEngineProfile(self)
        self.external_profile.setHttpUserAgent(
            "rougezhushou/0.70 (QtWebEngine; local desktop reference viewer)")
        self.handler = RougeSchemeHandler(self.local_profile)
        self.local_profile.installUrlSchemeHandler(b"rouge", self.handler)
        self.local_page = LocalPage(self.local_profile, self)
        self.channel = QWebChannel(self.local_page)
        self.bridge = ReaderBridge(self.channel)
        self.channel.registerObject("rougeBridge", self.bridge)
        self.local_page.setWebChannel(self.channel)
        self.web_view.setPage(self.local_page)
        self.local_page.load(QUrl("rouge://app/"))
        self.external = {}
        atexit.register(self.shutdown)
        app = QApplication.instance()
        app.aboutToQuit.connect(self.shutdown)
        # Two diagnostic windows can stay visible. Follow activation only once
        # Qt has finished moving its native rendering surface.
        app.focusWindowChanged.connect(self.follow_window, Qt.ConnectionType.QueuedConnection)

    @Slot()
    def follow_window(self):
        window = QApplication.activeWindow()
        if window is None or (self.active is not None and self.active.window() is window):
            return
        for reader in reversed(tuple(self.readers.values())):
            panel = reader()
            if panel is not None and panel.window() is window and panel.isVisible():
                self.mount(panel)
                return

    def mount(self, panel):
        key = id(panel)
        if key not in self.readers:
            panel.destroyed.connect(lambda _obj=None, key=key: self.destroyed_reader(key))
        self.readers.pop(key, None)
        self.readers[key] = ref(panel)
        if self.web_view.parentWidget() is not panel:
            # Reparenting the Chromium surface can synchronously hide/show its new parent.
            self.active = None
            panel.layout().addWidget(self.web_view, 1)
        self.active = panel
        if panel.external:
            self.bridge.display(None, None)
            if id(panel) not in self.external:
                page = ExternalPage(self.external_profile, self)
                self.external[id(panel)] = page
                panel.bind(page)
                page.load(QUrl(panel.result["url"]))
            self.web_view.setPage(self.external[id(panel)])
        else:
            self.web_view.setPage(self.local_page)
            self.bridge.display(panel, panel.document)
        self.web_view.show()

    def restore_visible(self):
        if self.web_view is None or (self.active is not None and self.active.isVisible()):
            return
        for reader in reversed(tuple(self.readers.values())):
            panel = reader()
            if panel is not None and panel.isVisible():
                self.mount(panel)
                return
        if self.active is not None:
            self.detach()

    def release_tree(self, page):
        for reader in tuple(self.readers.values()):
            panel = reader()
            if panel is not None and page.isAncestorOf(panel):
                self.release(panel)

    def detach(self):
        # Move the shared view out while the tab is still alive. Closing a dialog
        # must never let its QWidget destructor delete the application's view.
        self.active = None
        self.bridge.display(None, None)
        self.web_view.hide()
        self.web_view.setParent(self.parking)
        self.web_view.setPage(self.local_page)

    def destroyed_reader(self, key):
        self.readers.pop(key, None)
        if self.active is not None and id(self.active) == key:
            self.detach()
            QTimer.singleShot(0, self.restore_visible)
        if key in self.external:
            delete(self.external.pop(key))

    def release(self, panel):
        self.destroyed_reader(id(panel))

    @Slot()
    def shutdown(self):
        if self.web_view is None:
            return
        atexit.unregister(self.shutdown)
        WebReferenceHost.instance = None
        self.readers.clear()
        self.active = None
        self.web_view.setPage(None)
        delete(self.web_view)
        delete(self.parking)
        self.web_view = None
        for page in self.external.values():
            delete(page)
        self.external.clear()
        delete(self.local_page)
        delete(self.local_profile)
        delete(self.external_profile)
