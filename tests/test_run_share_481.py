from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from rouge.data_ref.catalog import catalog, operator_profiles, tactical_tools
from rouge.data_ref.map_prediction import map_data
from rouge.data_ref.run_settings import config_data
from rouge.ui.run_share import decode_share, encode_share, read_share
from rouge.ui.player_history_store import RunHistoryStore
from rouge.ui.player_replay import HISTORY_STYLE, ReplayPanel


def fixture():
    templates = map_data()["templates"]
    first = next(
        t
        for t in templates
        if config_data()["zones"][t["zone_id"]]["zoneIconId"] == "zone_1"
    )
    second = next(
        t
        for t in templates
        if config_data()["zones"][t["zone_id"]]["zoneIconId"] == "zone_2"
    )
    squad, settings = next(iter(config_data()["squads"].items()))
    ops = list(operator_profiles())[:3]
    relic = next(iter(catalog()["relics"]))
    tool = next(iter(tactical_tools()))
    history = []
    for template, gold in ((first, 41), (second, 18)):
        zone = template["zone_id"]
        node = template["nodes"][0]["id"]
        history.extend(
            [
                {
                    "kind": "map_confirmed",
                    "zone_id": zone,
                    "template_id": template["id"],
                },
                {
                    "kind": "floor_resources_read",
                    "zone_id": zone,
                    "at": 120 + gold,
                    "values": {"gold": gold, "private-user": 25},
                    "template_id": template["id"],
                    "source": "same_frame_zone_and_resources",
                    "screenshot": "SCREEN-PRIVATE",
                },
                {
                    "kind": "map_position_updated",
                    "zone_id": zone,
                    "at": 120 + gold,
                    "current": node,
                },
            ]
        )
    history.append(
        {
            "kind": "shop_items_read",
            "screenshot": "SHOP-PRIVATE",
            "title": "user-account",
        }
    )
    state = {
        "id": "PRIVATE-RUN-ID",
        "started_at": 1700000000,
        "config": {
            "squad": {"id": squad, "name": settings["name"], "captured_at": 5},
            "difficulty": {"value": 12, "captured_at": 5},
        },
        "operators": {
            ops[0]: {"present": True, "account": "private-account"},
            ops[1]: {"present": False},
            ops[2]: {"present": True},
        },
        "relics": {relic: {"held": True}},
        "tactical_tools": {tool: {"held": True}},
        "seed": "UNVERIFIED-PRIVATE-SEED",
        "history": history,
        "path": "C:/Users/private-user",
        "chat": "unrelated chat",
    }
    return state, first, second, ops, relic, tool


def resign(document):
    raw = json.dumps(
        document["run"], ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    document["sha256"] = sha256(raw).hexdigest()
    return json.dumps(document).encode()


class ReplayShareTests(unittest.TestCase):
    def test_share_limits_apply_in_both_directions_and_hard_links_are_readable(self):
        state, *_ = fixture()
        raw = encode_share(state)
        limit = 4 * 1024 * 1024
        with TemporaryDirectory() as folder:
            path = Path(folder) / "share.json"
            link = path.with_name("linked.json")
            path.write_bytes(raw.ljust(limit))
            os.link(path, link)
            self.assertEqual(read_share(link), decode_share(raw))
            with path.open("ab") as stream:
                stream.write(b" ")
            with self.assertRaisesRegex(ValueError, "4 MiB"):
                read_share(path)
        with patch("rouge.ui.run_share.MAX_BYTES", len(raw) - 1):
            with self.assertRaisesRegex(ValueError, "4 MiB"):
                encode_share(state)
        document = decode_share(raw)
        run = document["run"]
        run["history"] = [run["history"][0]] * 20_000
        run["summary"]["reading_count"] = 20_000
        decode_share(resign(document))
        run["history"].append(run["history"][0])
        run["summary"]["reading_count"] += 1
        with self.assertRaisesRegex(ValueError, "2 万"):
            decode_share(resign(document))
        with patch("rouge.ui.run_share.MAX_RECORDS", 1):
            with self.assertRaisesRegex(ValueError, "2 万"):
                encode_share(state)

    def test_same_frame_catalogue_identity_survives_without_raw_text(self):
        state, first, *_ = fixture()
        state["history"].append(
            dict(
                kind="map_node_content_confirmed",
                zone_id=first["zone_id"],
                node_id=first["nodes"][0]["id"],
                at=180,
                content=dict(
                    kind="battle",
                    title="猎犬病原",
                    variant_id="ro6_n_1_1",
                    source="same_frame_selected_node",
                    private="PRIVATE-CONTENT",
                ),
            )
        )
        raw = encode_share(state)
        self.assertNotIn(b"PRIVATE-CONTENT", raw)
        document = decode_share(raw)
        content = document["run"]["history"][-1]["content"]
        self.assertEqual(content["variant_id"], "ro6_n_1_1")
        content["extra"] = {"screenshot": "private"}
        with self.assertRaises(ValueError):
            decode_share(resign(document))

    def test_unknown_empty_and_partial_are_distinct(self):
        from rouge.ui.player_replay_archive import _held_label

        for state, expected in (
            ({}, "未读到"),
            (dict(inventory_verified=True, relic_count=0), "0 件"),
            (dict(fixture()[0], inventory_verified=False), "至少 1 件"),
        ):
            summary = decode_share(encode_share(state))["run"]["summary"]
            self.assertEqual(_held_label(summary), expected)

    def test_share_is_allowlisted_portable_and_contains_saved_reads(self):
        state, first, second, ops, relic, tool = fixture()
        before = deepcopy(state)
        raw = encode_share(state)
        for private in (
            b"PRIVATE",
            b"private",
            b"account",
            b"chat",
            b"shop_items_read",
        ):
            self.assertNotIn(private, raw)
        self.assertEqual(state, before)
        run = decode_share(raw)["run"]
        summary = run["summary"]
        self.assertEqual(
            (
                summary["difficulty"],
                summary["reading_count"],
                summary["confirmed_relics"],
            ),
            (12, 7, 1),
        )
        self.assertEqual(summary["zone"], second["zone_id"])
        self.assertIsNone(summary["seed"])
        self.assertEqual(
            run["confirmed"],
            {
                "relics": [relic],
                "operators": sorted((ops[0], ops[2])),
                "tactical_tools": [tool],
            },
        )
        self.assertEqual(run["history"][1]["values"], {"gold": 41})
        self.assertEqual(run["history"][4]["values"], {"gold": 18})
        self.assertEqual(run["history"][2]["current"], first["nodes"][0]["id"])
        self.assertEqual(run["history"][5]["current"], second["nodes"][0]["id"])

    def test_rejects_corruption_validly_resigned_bad_types_extra_fields_and_links(self):
        raw = encode_share(fixture()[0])
        tampered = json.loads(raw)
        tampered["run"]["summary"]["difficulty"] = 1
        with self.assertRaises(ValueError):
            decode_share(json.dumps(tampered).encode())
        for field, value in (
            ("difficulty", True),
            ("started_at", [1]),
            ("seed", "https://example.invalid"),
            ("screenshot", "private.png"),
        ):
            with self.subTest(field=field):
                tampered = json.loads(raw)
                tampered["run"]["summary"][field] = value
                with self.assertRaises(ValueError):
                    decode_share(resign(tampered))
        with self.assertRaises(ValueError):
            decode_share(b"[" * 2000 + b"]" * 2000)
        with self.assertRaises(ValueError):
            decode_share(b'{"run":0,' + raw[1:])
        with TemporaryDirectory() as temp:
            path = Path(temp) / "share.json"
            path.write_bytes(raw)
            self.assertEqual(read_share(path), decode_share(raw))
            alias = Path(temp) / "alias.json"
            os.link(path, alias)
            self.assertEqual(read_share(alias), decode_share(raw))

    def test_reject_link_even_when_target_is_valid(self):
        import stat

        with TemporaryDirectory() as temp:
            path = Path(temp) / "share.json"
            path.write_bytes(encode_share(fixture()[0]))
            original = Path.lstat

            def linked(part):
                if part == path:
                    return SimpleNamespace(st_mode=stat.S_IFLNK)
                return original(part)

            with patch.object(Path, "lstat", linked), self.assertRaises(ValueError):
                read_share(path)

    def test_dialog_workflow_uses_selected_run_and_leaves_local_data_intact(self):
        app = QApplication.instance() or QApplication([])
        state, first, second, ops, relic, tool = fixture()
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            run = SimpleNamespace(
                file=folder / "run.json", state={"id": "active", "history": []}
            )
            archive = RunHistoryStore(folder / "run-history").archive(state)
            original = archive.read_bytes()
            active = deepcopy(run.state)
            panel = ReplayPanel(run)
            panel.setObjectName("historyWindow")
            panel.setStyleSheet(HISTORY_STYLE)
            panel.resize(820, 640)
            panel.tabs.setCurrentWidget(panel.archive_page)
            panel.show()
            app.processEvents()
            card = panel.session_cards.item(1)
            self.assertIn("第 1 局", card.text())
            self.assertIn("结局未读到", card.text())
            self.assertIn("结算分未读到", card.text())
            self.assertIn("归档于", card.text())
            self.assertIn("已确认藏品 至少 1 件", card.text())
            self.assertIn(operator_profiles()[ops[0]]["name"], card.toolTip())
            self.assertNotIn(operator_profiles()[ops[1]]["name"], card.toolTip())
            QTest.mouseClick(
                panel.session_cards.viewport(),
                Qt.MouseButton.LeftButton,
                pos=panel.session_cards.visualItemRect(card).center(),
            )
            self.assertIs(panel.tabs.currentWidget(), panel.nodes)
            self.assertEqual(panel.nodes.view.graph["zone_id"], second["zone_id"])
            self.assertIn("18", panel.nodes.resource_pills.toolTip())
            path = folder / "export.json"
            path.write_bytes(b"old")
            with (
                patch.object(
                    QFileDialog, "getSaveFileName", return_value=(str(path), "")
                ),
                patch.object(
                    QMessageBox, "question", return_value=QMessageBox.StandardButton.No
                ),
            ):
                panel.export_share_button.click()
            self.assertEqual(path.read_bytes(), b"old")
            with (
                patch.object(
                    QFileDialog, "getSaveFileName", return_value=(str(path), "")
                ),
                patch.object(
                    QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes
                ),
                patch.object(QMessageBox, "information"),
            ):
                panel.export_share_button.click()
            self.assertEqual(
                decode_share(path.read_bytes())["run"]["summary"]["reading_count"], 7
            )
            panel.history_list_button.click()
            with patch.object(
                QFileDialog, "getOpenFileName", return_value=(str(path), "")
            ):
                panel.import_share_button.click()
            self.assertEqual(panel.reading_label.text(), "外部导入分享 · 只读复盘")
            self.assertIs(panel.tabs.currentWidget(), panel.nodes)
            self.assertEqual(panel.nodes.view.graph["zone_id"], second["zone_id"])
            panel.nodes.floor_tabs.setCurrentIndex(
                panel.nodes.floors.findData(first["zone_id"])
            )
            self.assertEqual(panel.nodes.view.graph["zone_id"], first["zone_id"])
            self.assertIn("41", panel.nodes.resource_pills.toolTip())
            panel.share_summary_button.click()
            self.assertTrue(panel.share_inventory.isReadOnly())
            for value in (
                operator_profiles()[ops[0]]["name"],
                catalog()["relics"][relic]["name"],
                tactical_tools()[tool]["name"],
            ):
                self.assertIn(value, panel.share_inventory.toPlainText())
            self.assertEqual(run.state, active)
            self.assertFalse(run.file.exists())
            self.assertEqual(list(archive.parent.iterdir()), [archive])
            self.assertEqual(archive.read_bytes(), original)
            panel.close()


if __name__ == "__main__":
    unittest.main()
