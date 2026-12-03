"""Register the reader scheme before any Qt fixture creates QApplication."""
from importlib.util import find_spec

if find_spec("PySide6") and find_spec("PySide6.QtWebEngineCore"):
    from rouge.ui.web_host import ensure_rouge_scheme_registered

    ensure_rouge_scheme_registered()
