"""Player surfaces use pinned PyQtDarkTheme styles without its Python runtime.

Upstream MIT attribution and exact generated files: data/player-theme/source.json.
Only owned opaque readers use this; the transparent toolbar/game overlay does not.
"""
from rouge.core.resources import DATA as PACKAGE_DATA
from functools import lru_cache
import json
from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette,QColor,QFont

DATA=PACKAGE_DATA/'player-theme'

@lru_cache(maxsize=3)
def assets(theme):
    filename={'light':'light.qss','dark':'dark.qss','reference':'reference.qss'}[theme]
    sheet=(DATA/filename).read_text('utf8').replace('@ICONS@',(DATA/'icons').as_posix())
    palette=QPalette()
    for group,roles in json.loads((DATA/'palettes.json').read_bytes())[theme].items():
        for role,color in roles.items():palette.setColor(QPalette.ColorGroup[group],QPalette.ColorRole[role],QColor(color))
    colors=json.loads((DATA/'source.json').read_bytes())['colors'][theme]
    background,foreground,border=colors['background'],colors['foreground'],colors['border']
    control={'light':'#e6e6eb','dark':'#2a2d2e','reference':'#303030'}[theme]
    sheet+=f'''
QDialog{{border:1px solid {border};border-radius:12px;}}
QPushButton{{background:{control};color:{foreground};border:0;border-radius:10px;padding:5px 10px;}}
QTabWidget::pane{{border:0;}}
QTabBar::tab{{background:{control};color:{foreground};border:0;border-radius:12px;padding:6px 13px;margin:2px;}}
QTabBar::tab:selected{{background:{foreground};color:{background};}}
QPushButton#popoverCloseButton{{border:0;background:transparent;padding:0;border-radius:8px;}}
QPushButton#popoverCloseButton:hover{{background:{control};}}
QLabel#popoverTitle{{background:transparent;font-weight:500;}}
'''
    return sheet,palette

def apply_theme(widget,theme='light',*,extra='',variant=None):
    variant=variant or ('reference'if theme=='dark'and widget.objectName()=='mapReferenceWindow'else theme)
    sheet,palette=assets(variant)
    widget.setProperty('playerTheme',theme)
    widget.setProperty('playerThemeVariant',variant)
    widget.setPalette(QPalette(palette))
    widget.setFont(QFont('Microsoft YaHei UI',9))
    # Even an identical stylesheet makes Qt restyle all retained child pages.
    stylesheet = sheet + extra
    if widget.styleSheet() != stylesheet:
        widget.setStyleSheet(stylesheet)
    if widget.property("rouge_frameless"):
        widget.set_frame_theme()
        # PlayerDialog draws this same style only over its actual panel rectangle.
        widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground,False)
