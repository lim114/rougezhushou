"""Shared document presentation for source-bound battle readers."""
from rouge.ui import reference_copy
from rouge.ui.web_host.documents import DocumentCard, DocumentPage, DocumentSection
from rouge.ui.web_host.panel import WebPanel


class BattleReading(WebPanel):
    """Native selectors own the query. Only the document owns reading state."""

    def __init__(self, owner, title):
        super().__init__(owner)
        self.source_reader = owner
        self.title = title

    def clear(self, notice=None):
        if notice is not None:
            notice.setText(notice.property("referenceBaseText"))
        self.publish(None)

    def render(self, text, technical="", *, preserve, notes="", focus=None):
        if preserve and focus is None and self.document is not None:
            focus = self.document.focus
        if not preserve:
            self.reading = dict(query="", scroll=0, expanded=[])
        sections = [DocumentSection("reading", "", (DocumentCard("", text),))]
        if notes:
            sections.append(DocumentSection("notes", "完整说明", (DocumentCard("", notes),), True))
        if technical:
            sections.append(DocumentSection("source", "来源与技术详情", (DocumentCard("", technical),), True))
        self.publish(DocumentPage(self.title, tuple(sections), focus=focus or ""))

    def mechanism(self, text, technical, notice, *, preserve, focus):
        base = notice.property("referenceBaseText")
        body, notes = reference_copy.mechanism_copy(text, base)
        notice.setText(base + ("\n\n" + notes if notes else ""))
        self.render(body, technical, preserve=preserve, notes=notes, focus=focus)
