


REFERENCE_STYLE='''
QDialog#mapReferenceWindow {background:#262528;color:#ededed;border:1px solid #585858;border-radius:12px;}
QDialog#mapReferenceWindow QWidget {background:#262528;}
QDialog#mapReferenceWindow QLabel {color:#ededed;background:transparent;}
QDialog#mapReferenceWindow QCheckBox {color:#ededed;background:transparent;}
QDialog#mapReferenceWindow QTabWidget::pane {background:#262528;border:0;}
QDialog#mapReferenceWindow QTabBar::tab {color:#d7d7d7;background:#333333;border:0;border-radius:9px;padding:6px 12px;}
QDialog#mapReferenceWindow QTabBar::tab:selected {background:#484848;color:white;}
QDialog#mapReferenceWindow QPushButton,QDialog#mapReferenceWindow QComboBox {color:#ededed;background:#303030;border:1px solid #585858;border-radius:7px;padding:5px;}
QDialog#mapReferenceWindow QPushButton:disabled {color:#929999;}
QDialog#mapReferenceWindow QLineEdit {color:#ededed;background:#2a2a2a;border:1px solid #585858;border-radius:7px;padding:6px;selection-background-color:#c1c7cb;selection-color:#262528;}
QDialog#mapReferenceWindow QPlainTextEdit,QDialog#mapReferenceWindow QTextBrowser,QDialog#mapReferenceWindow QListWidget,QDialog#mapReferenceWindow QTreeWidget {color:#ededed;background:#262528;border:1px solid #585858;}
'''


def readable(dialog):
    from rouge.ui.chrome.player_theme import apply_theme
    dialog.setObjectName('mapReferenceWindow');apply_theme(dialog,'dark',extra=REFERENCE_STYLE)


def prepare_reference_window(dialog,width,height):
    from PySide6.QtWidgets import QPushButton
    readable(dialog)
    for button in dialog.findChildren(QPushButton):button.setAutoDefault(False)
    area=dialog.screen().availableGeometry()
    dialog.resize(min(width,area.width()-40),min(height,area.height()-40))
