"""Visual groups for the native settings, overview and connection pages."""

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


CARD_STYLE = """
QFrame#controlCard {
    background: #26343e; border: 1px solid #445762; border-radius: 12px;
}
QFrame#controlCard QLabel { background: transparent; }
QLabel#controlCardTitle { color: #cce2e7; font-weight: 650; font-size: 14px; }
QLabel#controlValue { color: #f0f6f7; font-weight: 600; font-size: 16px; }
QFrame#controlCard QPushButton { min-height: 25px; padding: 5px 12px; }
QFrame#controlCard QCheckBox { spacing: 8px; min-height: 24px; }
QWidget#connectionSettings QFrame#controlCard { background: #f4f8f9; border-color: #cddde1; }
QWidget#connectionSettings QLabel#controlCardTitle { color: #23434c; }
QWidget#connectionSettings QLineEdit, QWidget#connectionSettings QComboBox { min-height: 24px; }
"""


def card(parent_layout, title):
    frame = QFrame()
    frame.setObjectName('controlCard')
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(12, 10, 12, 12)
    layout.setSpacing(7)
    heading = QLabel(title)
    heading.setObjectName('controlCardTitle')
    heading.setWordWrap(True)
    layout.addWidget(heading)
    parent_layout.addWidget(frame)
    return layout
