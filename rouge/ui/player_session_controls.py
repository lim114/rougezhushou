"""Normal-mode controls for the existing session and recognition services."""
from PySide6.QtCore import QSignalBlocker, QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget
from rouge.ui.control_cards import card


class SessionControls(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        sampling = card(layout, '本局与采样')
        reset = QPushButton('开始新局')
        reset.clicked.connect(self.confirm_new_run)
        sampling.addWidget(reset)

        self.windows = QComboBox()
        sampling.addWidget(self.windows)
        actions = QHBoxLayout()
        scan = QPushButton('重扫游戏窗口')
        scan.clicked.connect(self.scan)
        actions.addWidget(scan)
        connect = QPushButton('绑定所选窗口')
        connect.clicked.connect(owner.connect_game)
        actions.addWidget(connect)
        sampling.addLayout(actions)
        self.windows.currentIndexChanged.connect(owner.windows.setCurrentIndex)
        auto = QCheckBox('自动后台采样')
        auto.setChecked(owner.auto.isChecked())
        auto.toggled.connect(owner.auto.setChecked)
        owner.auto.toggled.connect(auto.setChecked)
        sampling.addWidget(auto)

        hardware = card(layout, '识别硬件加速')
        self.backend = QComboBox()
        self.backend.addItem('CPU 兼容', 'openvino')
        self.backend.addItem('核显 OpenVINO GPU 低延迟', 'openvino-gpu')
        self.backend.activated.connect(self.select_backend)
        hardware.addWidget(self.backend)
        self.status = QLabel()
        self.status.setWordWrap(True)
        hardware.addWidget(self.status)
        self.timer = QTimer(self, interval=350)
        self.timer.timeout.connect(self.refresh)

    def showEvent(self, event):
        super().showEvent(event)
        self.scan()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def scan(self):
        self.owner.refresh_windows()
        self.refresh()

    def refresh(self):
        owner = self.owner
        listing = owner.windows
        rows = [(listing.itemText(i), listing.itemData(i)) for i in range(listing.count())]
        with QSignalBlocker(self.windows):
            if rows != [(self.windows.itemText(i), self.windows.itemData(i)) for i in range(self.windows.count())]:
                self.windows.clear()
                for title, target in rows:
                    self.windows.addItem(title, target)
            self.windows.setCurrentIndex(listing.currentIndex())
        vision = owner.vision
        self.backend.setCurrentIndex(self.backend.findData(vision.backend or 'openvino'))
        self.backend.setEnabled(not vision.backend_restart)
        binding = vision.target
        location = f"采样目标 · {binding.get('title') or binding['pid']}" if binding else '尚未连接游戏'
        backend = ('核显加速已就绪' if vision.ready.backend == 'openvino-gpu' else 'CPU 识别已就绪') if vision.ready else '识别引擎尚未就绪'
        lines = (location, backend, vision.backend_status, owner.capture_status.text(), owner.sampling_status.text())
        status = '\n'.join(dict.fromkeys(line for line in lines if line))
        if status != self.status.text():
            self.status.setText(status)

    def select_backend(self):
        backend = self.backend.currentData()
        self.owner.vision_preferences.setValue('backend', backend)
        self.owner.vision.switch_backend(backend)
        self.refresh()

    def confirm_new_run(self):
        if QMessageBox.question(
            self, '开始新局', '归档上一局并清空本局记录及商店原图？',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) == QMessageBox.StandardButton.Yes:
            self.owner.reset_run()
            self.refresh()
