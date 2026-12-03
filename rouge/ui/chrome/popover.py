
from rouge.ui.chrome.player_window_frame import PlayerDialog
from PySide6.QtWidgets import QVBoxLayout

class ToolPopover(PlayerDialog):
    def __init__(self,title,content,parent,*,on_show=None,theme='dark',extra_style='',object_name='playerPopover'):
        super().__init__(parent);self.setWindowTitle(title)
        from rouge.ui.chrome.player_theme import apply_theme
        self.setObjectName(object_name);apply_theme(self,theme,extra=extra_style)
        self.on_show=on_show
        body=QVBoxLayout(self);self.header_bar=self.titleBar.hBoxLayout;self.title_label=self.titleBar.titleLabel;body.addWidget(content,1)

    def showEvent(self,event):
        super().showEvent(event)
        # Also covers hotkey/game-binding restoration, which bypasses open_*.
        if self.on_show is not None:self.on_show()
