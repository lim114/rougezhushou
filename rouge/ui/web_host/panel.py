from weakref import ref
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout


def mount_standalone(window, panel):
    """Standalone diagnostics and embedded readers borrow their containing window's view."""
    host = getattr(window, "web_host", None)
    if host is None:
        from .host import WebReferenceHost
        host = window.web_host = WebReferenceHost.instance or WebReferenceHost(window)
    host.mount(panel)
    return host


class WebPanel(QWidget):
    """Route state lives on its history entry, independently of the shared view."""
    external = False

    def __init__(self, parent=None):
        super().__init__(parent)
        # Confine the browser rendering surface to this child when Qt switches compositors.
        self.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        QVBoxLayout(self).setContentsMargins(0, 0, 0, 0)
        self.reading = dict(query="", scroll=0, expanded=[])
        self._source_reader = ref(self)
        self.document = None

    @property
    def source_reader(self):
        return self._source_reader()

    @source_reader.setter
    def source_reader(self, owner):
        self._source_reader = ref(owner)

    def showEvent(self, event):
        super().showEvent(event)
        mount_standalone(self.window(), self)

    def hideEvent(self, event):
        super().hideEvent(event)
        host = getattr(self.window(), "web_host", None)
        if host is not None and host.active is self:
            host.detach()
            QTimer.singleShot(0, host.restore_visible)

    def close_browser(self):
        host = self.window().web_host
        if host is not None:
            host.release(self)

    def request(self, key, raw):
        """Only interactive readers implement input handling."""
        return None

    def publish(self, document):
        previous = self.document
        self.document = document
        host = getattr(self.window(), "web_host", None)
        if host is not None and host.bridge.route is self:
            host.bridge.display(self, document)
        if document is None and previous is not None:
            self.reading = dict(query="", scroll=0, expanded=[])
            from rouge.ui.player_reference_window import ReferenceWindow
            window = self.window()
            if isinstance(window, ReferenceWindow):
                window.invalidate_reader(self.source_reader)
        return document is not None
