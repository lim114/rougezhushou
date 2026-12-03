"""Shared reading surface for catalogues with native condition selectors."""

import re
from PySide6.QtWidgets import QLabel

from rouge.ui.web_host.documents import DocumentCard, DocumentPage, DocumentSection
from rouge.ui.web_host.panel import WebPanel


class CatalogDocument(WebPanel):
    def __init__(self, source_reader, title):
        super().__init__()
        self.source_reader = source_reader
        self.title = title
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.hide()
        self.layout().addWidget(self.notice)
        self.setMinimumHeight(170)

    def display(self, text, source, *, preserve):
        self.notice.hide()
        sections = []
        for part in re.split(r"(?m)(?=^【[^】\n]+】)", text):
            if not part.strip():
                continue
            heading = re.match(r"【([^】\n]+)】", part)
            label = heading[1] if heading else ""
            body = part[heading.end() :] if heading else part
            sections.append(
                DocumentSection(str(len(sections)), label, (DocumentCard("", body),))
            )
        if source:
            sections.append(
                DocumentSection(
                    "source", "来源与技术详情", (DocumentCard("", source),), True
                )
            )
        document = DocumentPage(self.title, tuple(sections))
        if not preserve and document != self.document:
            self.reading = dict(query="", scroll=0, expanded=[])
        self.publish(document)

    def clear_document(self, message=""):
        self.notice.setText(message)
        self.notice.setVisible(bool(message))
        self.publish(None)
