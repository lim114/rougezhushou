"""Source-bound event documents. Only editable comparisons remain native."""

from hashlib import sha256
from urllib.parse import quote

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from rouge.data_ref import documented_event_flows as model
from rouge.ui.boss_hunt_view import _technical_json
from rouge.ui.chrome.navigation import navigation
from rouge.ui.chrome.player_window_frame import PlayerDialog
from rouge.ui.chrome.reference_style import prepare_reference_window
from rouge.ui.collapsible_section import QCollapsible
from rouge.ui.reference_copy import mechanism_copy
from rouge.ui.web_host.documents import (
    DocumentAction,
    DocumentCard,
    DocumentPage,
    DocumentSection,
)
from rouge.ui.web_host.panel import WebPanel


def verified_image(title, raw, path):
    if raw is None or QImage.fromData(raw).isNull():
        return DocumentCard(title, "图片暂缺")
    image = quote(path.removeprefix("rouge/data/")) + "?sha256=" + sha256(raw).hexdigest()
    return DocumentCard(title, image=image)


class DocumentedEventFlowPanel(WebPanel):
    """Scene and choice IDs are checked against the selected event, never list positions."""

    requested_choice = None
    reward_title = None

    def __init__(
        self, event_id, scene_id=None, parent=None, *, reference_model=None, defer_initial_refresh=False
    ):
        super().__init__(parent)
        self.reference_model = reference_model or model
        self.event_id = event_id
        self.result = self.scene_id = self.choice_id = self.battle_dialog = None
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.retry = QPushButton("重新核对流程")
        self.retry.clicked.connect(self.refresh_reference)
        for widget in (self.notice, self.retry):
            self.layout().addWidget(widget)
            widget.hide()
        self.conditions = None
        self.links = {}
        if not defer_initial_refresh:
            self.refresh_reference(initial_scene=scene_id, initial=True)

    def add_condition_row(self, row):
        if self.conditions is None:
            self.conditions = QCollapsible("仅本页对照条件", expandedIcon="▼", collapsedIcon="▶")
            self.conditions.setDuration(0)
            self.conditions.content().hide()
            self.conditions.toggled.connect(self.conditions.content().setVisible)
            self.conditions.setAccessibleName("仅对照资料，不修改本局的条件")
            self.layout().addWidget(self.conditions)
        widget = QWidget()
        row.setContentsMargins(0, 0, 0, 0)
        widget.setLayout(row)
        self.conditions.addWidget(widget)

    def _close_battle(self):
        if self.battle_dialog is not None:
            self.battle_dialog.close()

    def close_dependents(self):
        self._close_battle()

    def clear_reference(self):
        self.close_dependents()
        self.result = self.scene_id = self.choice_id = None
        self.links.clear()
        self.notice.setText(self.reference_model.UNAVAILABLE)
        self.notice.show()
        self.retry.show()
        self.update_conditions(None)
        self.publish(None)

    def _fresh_reference(self):
        return self.reference_model.reference(self.event_id)

    def refresh_reference(self, *_, initial_scene=None, initial=False):
        fresh = self._fresh_reference()
        if fresh is None or (
            self.result is not None and self.result["source_identity"] != fresh["source_identity"]
        ):
            self.clear_reference()
            return False
        self.notice.hide()
        self.retry.hide()
        self.result = fresh
        if initial:
            self.scene_id = (
                initial_scene if initial_scene in fresh["scenes"] else fresh["event"]["entry_scene_id"]
            )
        if self.scene_id not in fresh["event"]["scene_ids"]:
            self.scene_id = None
        if self.choice_id not in self.choice_ids():
            self.choice_id = None
        return self.render()

    def choice_ids(self):
        if self.result is None or self.scene_id is None:
            return ()
        return self.result["scenes"][self.scene_id]["choice_ids"]

    def select_scene(self, sid, cid=None):
        if self.result is None or (sid is not None and sid not in self.result["event"]["scene_ids"]):
            return False
        ids = self.result["scenes"][sid]["choice_ids"] if sid is not None else ()
        if cid is not None and ids.count(cid) != 1:
            return False
        self.close_dependents()
        self.scene_id = sid
        self.choice_id = (
            cid if cid is not None else self.requested_choice if self.requested_choice in ids else None
        )
        return self.render()

    def select_choice(self, cid):
        return cid is not None and self.select_scene(self.scene_id, cid)

    def select_original(self):
        ids = self.choice_ids()
        return len(ids) == 1 and self.select_choice(ids[0])

    def update_conditions(self, choice):
        """Specialized readers expose their own editable comparison parameters."""

    def add_link(self, key, label, callback, *, enabled=True):
        self.links[key] = (DocumentAction(key, label, enabled=enabled), callback)

    def extra_cards(self, choice):
        return ()

    def reward_available(self, choice):
        return self.reference_model.shows_reward(self.result, self.scene_id, self.choice_id, choice=choice)

    def battle_link(self, choice, allowed):
        stages = choice["stage_ids"] if choice else ()
        if stages:
            originals = self.result["data"]["originals"]["stages"]
            known = len(stages) == 1 and stages[0] in originals
            label = "查看" + originals[stages[0]]["name"] + "固定作战资料" if known else "关卡待确认"
            self.add_link("battle", label, type(self).open_battle, enabled=allowed and known)
        if not allowed:
            self._close_battle()

    def link_context(self, key):
        if key not in self.links:
            return None
        return self.result["source_identity"], self.event_id, self.scene_id, self.choice_id

    def next_label(self, choice):
        return "查看后续情景"

    def render(self):
        result = self.result
        event = result["event"]
        ref = self.reference_model
        choice = ref.choice_reference(result, self.scene_id, self.choice_id)
        self.update_conditions(choice)
        self.links.clear()
        if self.scene_id != event["entry_scene_id"]:
            self.add_link("start", "回到最初情景", type(self).go_start)
        allowed = bool(choice and choice.get("listed_condition_match") is not False)
        if choice and choice["next_scene_id"]:
            self.add_link("next", self.next_label(choice), type(self).follow_scene, enabled=allowed)
        self.battle_link(choice, allowed)
        cards = list(self.extra_cards(choice))
        if self.reward_title and self.reward_available(choice):
            cards.append(
                verified_image(self.reward_title, ref.icon_bytes(), result["data"]["icon_reference"]["file"])
            )
        text = ref.player_text(result, self.scene_id, self.choice_id, prepared_choice=choice)
        summary = mechanism_copy(text, "", extra_detail_headings=("【范围与未知】",))[0]
        if self.scene_id is None and self.requested_choice in result["choices"]:
            summary = ref.phase_prompt(result, self.requested_choice)
        scene_actions = tuple(
            DocumentAction("scene:" + sid, ref.scene_label(result, sid), sid == self.scene_id)
            for sid in event["scene_ids"]
        )
        choices = []
        for cid in self.choice_ids():
            title = result["choices"][cid].get("title")
            if title is None:
                title = result["data"]["originals"]["choices"][cid]["title"]
            choices.append(
                DocumentAction("choice:" + cid, model.version._plain(title), cid == self.choice_id)
            )
        detail = _technical_json({"reference": result, "scene": self.scene_id, "choice": choice})
        links = tuple(action for action, _ in self.links.values())
        return self.publish(
            DocumentPage(
                event["title"],
                (
                    DocumentSection(
                        "scene",
                        "情景与选项",
                        (
                            DocumentCard("", actions=scene_actions),
                            DocumentCard("", actions=tuple(choices)),
                        ),
                    ),
                    DocumentSection(
                        "result", "选项与结果", (DocumentCard("", summary, actions=links), *cards)
                    ),
                    DocumentSection(
                        "sources",
                        "来源与技术详情",
                        (DocumentCard("资料说明", text), DocumentCard("核对依据", detail)),
                        details=True,
                    ),
                ),
                (DocumentAction("refresh", "重新核对流程"),),
            )
        )

    def activate(self, key):
        if self.document is None or not self.document.allows(key):
            return False
        if key == "refresh":
            return self.refresh_reference()
        if key.startswith(("scene:", "choice:")):
            if not self._recheck():
                return False
            kind, value = key.split(":", 1)
            return self.select_scene(value) if kind == "scene" else self.select_choice(value)
        return self.links[key][1](self)

    def _recheck(self):
        if self.result is None or self._fresh_reference() != self.result:
            self.clear_reference()
            return False
        return True

    def go_start(self):
        return self._recheck() and self.select_scene(self.result["event"]["entry_scene_id"])

    def follow_scene(self):
        if not self._recheck():
            return False
        choice = self.reference_model.choice_reference(self.result, self.scene_id, self.choice_id)
        if choice is None or choice["next_scene_id"] is None or choice.get("listed_condition_match") is False:
            return False
        return self.select_scene(choice["next_scene_id"])

    def open_battle(self):
        if not self._recheck():
            return False
        choice = self.reference_model.choice_reference(self.result, self.scene_id, self.choice_id)
        if choice is None or len(choice["stage_ids"]) != 1 or choice.get("listed_condition_match") is False:
            return False
        sid = choice["stage_ids"][0]
        if sid not in self.result["data"]["originals"]["stages"]:
            return False
        opened = navigation.open("open_stage", self, sid)
        if opened is not None:
            return opened
        self._close_battle()
        self.battle_dialog = navigation.open("CurrentBattleDialog", sid, self)
        self.battle_dialog.show()
        return True

    def closeEvent(self, event):
        self.close_dependents()
        super().closeEvent(event)


class ConfiguredBattleFlow(DocumentedEventFlowPanel):
    def battle_link(self, choice, allowed):
        hint = bool(choice and choice["has_documented_battle_link"])
        target = (
            self.reference_model.battle_target(self.result, self.scene_id, self.choice_id, choice=choice)
            if hint
            else None
        )
        if hint:
            self.add_link(
                "battle",
                "查看本选项的作战配置与固定地图",
                type(self).open_battle,
                enabled=allowed and target is not None,
            )
        if target is None or not allowed:
            self._close_battle()
        elif self.battle_dialog is not None and self.battle_dialog.isVisible():
            self.battle_dialog.panel.refresh_reference()

    def open_battle(self):
        if not self._recheck():
            return False
        target = self.reference_model.battle_target(self.result, self.scene_id, self.choice_id)
        if target is None:
            self._close_battle()
            self.render()
            return False
        opened = navigation.open("open_event_battles", self, target["event_id"], target["choice_id"])
        if opened is not None:
            return opened
        self._close_battle()
        self.battle_dialog = navigation.open(
            "CurrentEventBattlesDialog", target["event_id"], target["choice_id"], parent=self
        )
        self.battle_dialog.show()
        return True


def install_event_dialog(dialog, title, panel):
    dialog.setWindowTitle(title)
    dialog.panel = panel
    QVBoxLayout(dialog).addWidget(panel)
    dialog.finished.connect(panel.close_dependents)
    if isinstance(dialog, PlayerDialog):
        prepare_reference_window(dialog, 760, 600)
    else:
        from rouge.ui.chrome.reference_style import readable

        dialog.resize(1100, 820)
        readable(dialog)


def event_page(owner, title, panel):
    from rouge.ui.chrome.reference_style import REFERENCE_STYLE
    from rouge.ui.player_reference_window import ToolPage

    page = ToolPage(title, panel, owner, object_name="mapReferenceWindow", extra_style=REFERENCE_STYLE)
    page.panel = panel
    page.finished.connect(panel.close_dependents)
    page.resize(760, 600)
    for button in panel.findChildren(QPushButton):
        button.setAutoDefault(False)
    return page


class DocumentedEventFlowDialog(PlayerDialog):
    def __init__(self, event_id, scene_id=None, parent=None):
        super().__init__(parent)
        install_event_dialog(self, "事件选项、奖励与后续", DocumentedEventFlowPanel(event_id, scene_id, self))
