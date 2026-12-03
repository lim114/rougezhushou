import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from rouge.ui import current_startup_view as view
from tests import event_document_checks as evt


class StartupMissingImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def test_missing_and_corrupt_image_keep_name_and_explanation(self):
        dialog = view.CurrentStartupDialog(view.model.locate("choices", "choice_ro6_startbuff_7"))
        self.addCleanup(evt.dispose, dialog)
        panel = dialog.panel
        name, text = evt.pictures(panel)[0].title, evt.text(panel)
        self.assertTrue(evt.pictures(panel)[0].image)
        with TemporaryDirectory() as folder:
            missing, corrupt = Path(folder) / "missing.png", Path(folder) / "corrupt.png"
            corrupt.write_bytes(b"not PNG")
            for path in (missing, corrupt):
                with (
                    self.subTest(path=path.name),
                    patch.object(view, "QImage", side_effect=lambda _: QImage(str(path))),
                ):
                    panel.render()
                    self.assertEqual(evt.pictures(panel)[0].text, "图片暂缺")
                    self.assertFalse(evt.pictures(panel)[0].image)
                    self.assertEqual(evt.pictures(panel)[0].title, name)
                    self.assertEqual(evt.text(panel), text)
        panel.render()
        self.assertTrue(evt.pictures(panel)[0].image)
        self.assertEqual(evt.pictures(panel)[0].text, "")
