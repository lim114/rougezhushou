import unittest
from hashlib import sha256
from unittest.mock import patch

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from rouge.ui import current_agency_view as agency
from rouge.ui import current_peace_view as peace
from rouge.ui import current_scout_view as scout
from rouge.ui import current_shadow_view as shadow


class ImageFallbackReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        image = QImage(8, 8, QImage.Format.Format_ARGB32)
        image.fill(0xFFEEEEEE)
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        cls.png = bytes(data)

    def test_reward_cards_valid_bad_missing_and_hidden(self):
        from rouge.ui import current_reconstruction_view as reconstruction
        from rouge.ui import current_resting_view as resting
        from tests.event_document_checks import pictures

        for module, cls, predicate in (
            (peace, peace.CurrentPeacePanel, "shows_reward"),
            (scout, scout.CurrentScoutPanel, "shows_return_item"),
            (shadow, shadow.CurrentShadowPanel, "shows_reward"),
            (reconstruction, reconstruction.CurrentReconstructionPanel, "shows_reward"),
            (resting, resting.CurrentRestingPanel, "shows_reward"),
        ):
            panel = cls()
            self.addCleanup(panel.close)
            for raw in (self.png, b"broken image", None):
                with (
                    self.subTest(reader=cls.__name__, missing=raw is None),
                    patch.object(module.model, predicate, return_value=True),
                    patch.object(module.model, "icon_bytes", return_value=raw) as read,
                ):
                    panel.render()
                    read.assert_called_once_with()
                    (card,) = pictures(panel)
                    self.assertTrue(card.title)
                    self.assertEqual(bool(card.image), raw == self.png)
                    if card.image:
                        self.assertTrue(card.image.endswith("?sha256=" + sha256(raw).hexdigest()))
                    else:
                        self.assertIn("图片暂缺", card.text)
            with (
                patch.object(module.model, predicate, return_value=False),
                patch.object(module.model, "icon_bytes") as read,
            ):
                panel.render()
                read.assert_not_called()
                self.assertFalse(pictures(panel))

    def test_profession_pair_valid_bad_missing_and_hidden(self):
        panel = agency.CurrentAgencyPanel()
        self.addCleanup(panel.close)
        choice = {"role": "promoted", "profession_pair": ["先锋", "近卫"]}
        for raw in (self.png, b"broken image", None):
            with (
                self.subTest(missing=raw is None),
                patch.object(agency.model, "icon_bytes", return_value=raw) as read,
            ):
                label, *cards = panel.extra_cards(choice)
                self.assertEqual(read.call_count, 2)
                self.assertIn("先锋或近卫", label.title)
                self.assertEqual([c.title for c in cards], choice["profession_pair"])
                for card in cards:
                    self.assertEqual(bool(card.image), raw == self.png)
                    if card.image:
                        self.assertTrue(card.image.endswith("?sha256=" + sha256(raw).hexdigest()))
                    else:
                        self.assertIn("图片暂缺", card.text)
        with patch.object(agency.model, "icon_bytes") as read:
            self.assertFalse(panel.extra_cards(None))
            read.assert_not_called()
