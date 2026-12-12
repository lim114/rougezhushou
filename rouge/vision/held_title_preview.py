"""Current-frame catalog lookups for a visible, expanded inventory.

This yields transient display names only. The complete reader is still the
owner of the observation, counters, variant corrections and run history.
"""
from statistics import median

import cv2
import numpy as np

from rouge.data_ref.held_cards import held_item_index
from rouge.vision.relic_recognition import _refined_template, artwork_families
from rouge.vision.run_recognition import held_controls_aligned


def _matches_icon(patch, rid):
    # Normalize a card to 156 x 60. The illustration occupies about 3/5
    # of its height. Match opaque artwork, not the animated background.
    for size in (37, 39, 35):
        template = _refined_template(rid, size)
        if template is None:
            continue
        art, mask = template
        h, w = mask.shape
        diff = cv2.matchTemplate(patch, art, cv2.TM_SQDIFF_NORMED, mask=mask)
        error, _, (x, y), _ = cv2.minMaxLoc(diff)
        if error > .10 or abs(x+w/2-29) >= 8 or abs(y+h/2-28) >= 9:
            continue
        # Similar overall brightness is insufficient for low-contrast art.
        a = art[mask != 0].astype(np.float32).ravel()
        b = patch[y:y+h, x:x+w][mask != 0].astype(np.float32).ravel()
        a -= a.mean()
        b -= b.mean()
        if a @ b > .75 * np.linalg.norm(a) * np.linalg.norm(b):
            return True
    return False


def preview_names(image, rows):
    """Require a regular grid of green titles and the matching adjacent icons."""
    anchors = {}
    for box, text, score in rows:
        name = text.replace(' ', '')
        if any(word in name for word in ('购买', '刷新', '价格', '当前余额', '技能', '分支', '收藏品增益')):
            return ()
        if score >= .9:
            anchors[name] = {'text': name, 'box': box}
    held = anchors.get('收起')
    if not held or not held_controls_aligned(anchors, held):
        return ()
    h, w = image.shape[:2]
    footer = min(y for _, y in held['box'])
    _, index = held_item_index()
    titles = []
    for box, text, score in rows:
        name = text.replace(' ', '')
        if score < .95 or len(index.get(name, ())) != 1:
            continue
        x, y = np.min(box, axis=0).astype(int)
        right, bottom = np.max(box, axis=0).astype(int)
        if bottom >= footer or x >= right or y >= bottom:
            continue
        hsv = cv2.cvtColor(image[y:bottom, x:right], cv2.COLOR_BGR2HSV)
        if cv2.countNonZero(cv2.inRange(hsv, (59, 50, 100), (91, 255, 255))) < .07*hsv.shape[0]*hsv.shape[1]:
            continue
        titles.append((name, index[name][0], x, y))

    # Measure both axes independently. Different aspect ratios stretch the
    # same card differently. Do not estimate a grid from a single title.
    columns, lines = [], []
    for _, _, x, y in titles:
        for _, _, u, v in titles:
            if abs(v-y) < .03*h and .21*w < u-x < .34*w:
                columns.append(u-x)
            if abs(u-x) < .03*w and .13*h < v-y < .20*h:
                lines.append(v-y)
    if len(columns) < 2 or len(lines) < 2:
        return ()
    dx, dy = median(columns), median(lines)
    sx, sy = 156/dx, 60/dy
    scaled = cv2.resize(image, None, fx=sx, fy=sy, interpolation=cv2.INTER_AREA)
    names = []
    for name, rid, x, y in titles:
        if rid in artwork_families():
            continue
        if not any(abs(abs(x-u)-step*dx) < .06*dx and abs(y-v) < .12*dy
                   for _, _, u, v in titles for step in (1, 2)):
            continue
        left, top = round(x*sx)-52, round(y*sy)-5
        if left < 0 or top+55 > len(scaled):
            continue
        patch = scaled[max(top, 0):top+55, left:left+54]
        if top < 0:
            patch = cv2.copyMakeBorder(patch, -top, 0, 0, 0, cv2.BORDER_CONSTANT)
        if _matches_icon(patch, rid):
            names.append(name)
    return tuple(dict.fromkeys(names))
