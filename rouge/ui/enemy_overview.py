"""Build grouped enemy cards from the same exact references as the branch selector."""
from urllib.parse import quote

from rouge.data_ref.current_enemy_traits import MOTION, ATTACK, DAMAGE
from rouge.ui.web_host.documents import DocumentAction, DocumentCard, DocumentSection


def verified_image(info):
    """Called only after the reference reader verifies both the blob and its digest."""
    return quote(info["file"].removeprefix("rouge/data/")) + "?sha256=" + info["sha256"]


def overview_cells(enemy,forecast=None):
    traits=enemy.get('declared_traits')or{};values=traits.get('values')or{}
    kinds=[MOTION.get(values.get('motion'),'行动方式未核对'),ATTACK.get(values.get('applyWay'),'攻击途径未核对')]
    damage=traits.get('handbook_damage_types')
    if damage:kinds.append('图鉴：'+'、'.join(DAMAGE.get(v,'类型未核对')for v in damage))
    text='\n'.join(enemy['abilities'])or enemy['description']or'尚无独立说明，请查看完整资料。'
    from rouge.data_ref.enemy_components import component_numbers
    return [enemy['name'],*component_numbers(forecast),'\n'.join(kinds),text]


def enemy_sections(enemies, entries, forecasts, images, tiers):
    visible = {key for _, key, _ in entries}
    groups = {tier: [] for tier in (*tiers, None)}
    for enemy in enemies:
        key = enemy["key"]
        if key not in visible:
            continue
        name, hp, attack, defense, resistance, traits, description = overview_cells(enemy, forecasts.get(key))
        values = " · ".join(f"{label} {value}" for label, value in zip(
            ("生命", "攻击", "防御", "法抗"), (hp, attack, defense, resistance)
        ) if value != "未知")
        lines = [traits, description]
        if values:
            lines.insert(0, "关卡与难度修正分项（完整面板待确认）\n" + values)
        groups[enemy["tier"]].append(DocumentCard(
            name, "\n".join(lines), images.get(key, ""),
            (DocumentAction("enemy:" + key, "查看机制 · 引用资料" + str(enemy["reference_index"] + 1)),),
        ))
    return tuple(DocumentSection(f"tier-{tier}", tiers.get(tier, "类别未确认"), tuple(cards), True)
                 for tier, cards in groups.items() if cards)
