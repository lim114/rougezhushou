"""Assertions over the reader contract, independent of Chromium layout."""


def player_text(reader):
    if reader.document is None:
        return reader.notice.text()
    return "".join(
        ("【" + section.title + "】" if section.title else "") + card.text
        for section in reader.document.sections
        if not section.details
        for card in section.cards
    )


def source_text(reader):
    if reader.document is None:
        return ""
    return "\n".join(
        card.text
        for section in reader.document.sections
        if section.details
        for card in section.cards
    )


def mark_reading(reader):
    assert reader.document is not None
    reader.reading.update(query="条件", scroll=37, expanded=["source"])
    return reader.document, dict(reader.reading)
