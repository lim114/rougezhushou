"""Assertions on the public document, independent of private browser controls."""
from copy import deepcopy


def section_text(reader, key="reading"):
    if reader.document is None:
        return ""
    return next(section.cards[0].text for section in reader.document.sections if section.key == key)


def check_reading(case, panel):
    """The browser integration tests cover delivery. Here each adapter must preserve its state."""
    reader = panel.reader
    case.assertIsNotNone(reader.document)
    reader.reading = dict(query="资料", expanded=["source"], scroll=37)
    expected = deepcopy((reader.document, reader.reading))
    case.assertTrue(panel.refresh_reference())
    case.assertEqual((reader.document, reader.reading), expected)
