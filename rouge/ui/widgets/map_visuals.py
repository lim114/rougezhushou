
from rouge.data_ref.map_art import ART
from PySide6.QtGui import QImage
from rouge.data_ref.map_art import art_manifest
from rouge.data_ref.run_settings import config_data
from functools import lru_cache

ICONS={'起点':'start','作战':'combat','紧急作战':'emergency-combat','险路恶敌':'danger-enemy',
 '不期而遇':'encounter','得偿所愿':'wish','失与得':'gain-loss','先行一步':'first-step',
 '狭路相逢':'narrow-meet','羽瞰点':'overlook','曲折密道':'winding-path',
 '诡意行商':'rogue-trader','秘境行商':'secret-trader','安全的角落':'safe-corner',
 '应急助力':'emergency-aid','“居民”据点':'settlement','居民据点':'settlement',
 '误入奇境':'wrong-turn','命运所指':'fate-choice','险路小径':'danger-path',
 '险路尽头':'danger-end','未知的诡秘':'unknown-mystery','未知的凶戾':'unknown-ferocity'}


def zone_info(graph):
    zone=config_data()['zones'].get((graph or {}).get('zone_id'),{})
    icon=zone.get('zoneIconId');floor=next((i for i in range(1,7)if icon==f'zone_{i}'),None)
    return zone.get('name')or'区域未确认',floor


def node_style(node, *, include_history=False):
    """Use the observed face on the chart. The saved-node finder also searches history."""
    observed=node.get('observed_type');remembered=node.get('remembered_type') if include_history else None
    if observed=='林间空地':return observed,('原为'+remembered if remembered else'已读空地'),'history'if remembered else'observed'
    if observed and not observed.startswith(('未知','类型未确认')):return observed,'已读','observed'
    if remembered:return remembered,'本局记录','history'
    if not include_history and observed in ICONS:return observed,'尚未揭示','unknown'
    if node.get('template_type'):return node['template_type'],'模板固定','template'
    if observed in ICONS:return observed,'尚未揭示','unknown'
    return None,'类型未确认','unknown'


@lru_cache(maxsize=1)
def node_atlas():return QImage(str(ART/'nodes.png'))


@lru_cache(maxsize=len(ICONS))
def node_sprite(kind):
    """One original atlas crop for map painting and exact source-node cards."""
    key = ICONS.get(kind)
    if key is None:
        return QImage()
    sprite = art_manifest()['sprites'].get(key)
    if sprite:
        import numpy as np
        icon = node_atlas().copy(sprite['x'], sprite['y'], sprite['width'], sprite['height'])
        if not icon.isNull():
            icon = icon.convertToFormat(QImage.Format.Format_RGBA8888)
            alpha = np.frombuffer(icon.bits(), np.uint8).reshape(icon.height(), icon.width(), 4)[:, :, 3]
            ys, xs = np.where(alpha > 16)
            if len(xs):
                return icon.copy(int(xs.min()), int(ys.min()), int(xs.max()-xs.min()+1), int(ys.max()-ys.min()+1))
    return QImage(str(ART.parent / 'ui-icons' / 'missing-node-image.png'))


@lru_cache(maxsize=3)
def floor_background(floor):
    # The packaged sixth-floor artwork is named area-1.
    name = f'area-{floor % 6 + 1}.png' if floor else 'blindness.png'
    return QImage(str(ART / name))
