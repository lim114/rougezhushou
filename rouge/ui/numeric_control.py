from PySide6.QtWidgets import QDoubleSpinBox

def number(value=0, maximum=100000, decimals=2):
    control = QDoubleSpinBox()
    control.setRange(0, maximum)
    control.setDecimals(decimals)
    control.setValue(value)
    return control
