"""Public reading data. Actions identify choices on the current document only."""
import msgspec


class DocumentAction(msgspec.Struct, frozen=True):
    key: str
    label: str
    active: bool = False
    enabled: bool = True


class DocumentCard(msgspec.Struct, frozen=True):
    title: str
    text: str = ""
    image: str = ""
    actions: tuple[DocumentAction, ...] = ()


class DocumentSection(msgspec.Struct, frozen=True):
    key: str
    title: str
    cards: tuple[DocumentCard, ...]
    details: bool = False


class DocumentPage(msgspec.Struct, frozen=True):
    title: str
    sections: tuple[DocumentSection, ...]
    actions: tuple[DocumentAction, ...] = ()

    focus: str = ""
    interaction: str = ""
    payload: dict = msgspec.field(default_factory=dict)

    def allows(self, key):
        return any(a.enabled and a.key == key for a in self.actions) or any(
            a.enabled and a.key == key for section in self.sections
            for card in section.cards for a in card.actions
        )
