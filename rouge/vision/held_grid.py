"""Read titles and controls directly on dense, three-column inventories.

The measurements here locate current ink, never inventory identities. Only
the regular title/icon verifier can publish a result, and only as a preview.
"""
from functools import lru_cache
import os
from pathlib import Path
from statistics import median

import cv2
import numpy as np


def _grid(image):
    h, w = image.shape[:2]
    ink = cv2.inRange(cv2.cvtColor(image, cv2.COLOR_BGR2HSV), (59, 50, 100), (91, 255, 255))
    # Join glyph strokes at the current scale. Quotes and suffixes can split
    # off, so use the components for row spacing, then recrop the actual ink.
    joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE,
                              np.ones((round(h*.003)|1, round(w*.008)|1), np.uint8))
    groups = []
    contours = cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    boxes = sorted(map(cv2.boundingRect, contours), key=lambda b: b[1])
    for x, y, width, height in boxes:
        if not (.014*h <= height <= .04*h and 1.3*height <= width < .25*w and y < .86*h):
            continue
        if not groups or y-groups[-1][0][1] > .009*h:
            groups.append([])
        groups[-1].append((x, y, height))
    rows = [sorted(group) for group in groups if len(group) == 3]
    if len(rows) < 2:
        return
    xs = [round(median(c[0] for c in col)) for col in zip(*rows)]
    ys = [round(median(title[1] for title in row)) for row in rows]
    dx = (xs[2]-xs[0])/2
    dy = min(np.diff(ys))
    if not (.21*w < dx < .34*w and .13*h < dy < .20*h and abs(xs[1]-xs[0]-dx) < .06*dx):
        return
    font = round(median(c[2] for row in rows for c in row))
    titles = []
    for y in range(ys[0], min(ys[-1]+font, round(h*.86)), dy):
        top = max(0, y-font//4)
        for x in xs:
            left = x-font//4
            if left < .27*dx:
                return
            region = ink[top:y+round(font*1.25), left:x+round(.71*dx)]
            cols = np.flatnonzero(np.count_nonzero(region, axis=0) >= max(2, font//9))
            if not len(cols):
                return
            gaps = np.flatnonzero(np.diff(cols) > 1.2*font)
            last = cols[gaps[0]] if len(gaps) else cols[-1]
            lines = np.flatnonzero(np.count_nonzero(region[:, :last+1], axis=1) >= max(2, font//7))
            if not len(lines) or lines[-1]-lines[0] < .55*font:
                return
            titles.append((left+cols[0], top+lines[0], left+last+1, top+lines[-1]+1))
    return titles, dx, dy


def _shape(mask):
    pixels = cv2.resize(mask, (32, 16), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
    pixels -= pixels.mean()
    return pixels / max(1., np.linalg.norm(pixels))


@lru_cache(maxsize=1)
def _control_shapes():
    """Build local veto templates once. These never supply an item name."""
    from PIL import Image, ImageDraw, ImageFont
    labels = ('确认购买', '购买', '刷新', '技能', '分支+', '分支', '价格', '当前余额', '收藏品增益')
    folder = Path(os.environ['WINDIR']) / 'Fonts'
    shapes = []
    for face in ('msyh.ttc', 'simhei.ttf', 'simsun.ttc'):
        path = folder / face
        if not path.is_file():
            continue
        for size in (18, 23, 29):
            font = ImageFont.truetype(str(path), size)
            for label in labels:
                glyphs = Image.new('L', (180, 50))
                ImageDraw.Draw(glyphs).text((0, 0), label, font=font, fill=255)
                for cutoff in (90, 160):
                    mask = cv2.inRange(np.asarray(glyphs), cutoff, 255)
                    x, y, w, h = cv2.boundingRect(mask)
                    shapes.append(_shape(mask[y:y+h, x:x+w]))
    return np.stack(shapes) if shapes else None


def _clear_of_controls(gray):
    # A roster or shop can cover only a small part of an otherwise intact
    # inventory. Search the whole panel, including dark and tightly set words.
    templates = _control_shapes()
    if templates is None:
        return False
    h, w = gray.shape
    kernel = np.ones((3, round(w*.0045)|1), np.uint8)
    queries = []
    for threshold in (95, 40):
        mask = cv2.inRange(gray[:round(.875*h)], threshold, 255)
        joined = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        for c in cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            x, y, width, height = cv2.boundingRect(c)
            if not (.012*h <= height <= .038*h and 1.32*height <= width <= 5*height):
                continue
            right, bottom = x+width, y+height
            region = mask[y:bottom, x:right]
            if cv2.countNonZero(region) <= .14*width*height:
                continue
            if threshold == 40 and gray[y:bottom, x:right].max() >= 95:
                continue
            queries.append(_shape(region))
    if not queries:
        return True
    scores = cv2.gemm(np.stack(queries), templates, 1., None, 0., flags=cv2.GEMM_2_T)
    return scores.max() < .50


def read_grid(image, recognizer, *, previous=None):
    if image.ndim != 3 or image.shape[2] != 3:
        return []
    grid = _grid(image)
    if grid is None:
        return []
    titles, dx, dy = grid
    h, w = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    for x, y, right, bottom in titles:
        # Check the presence of the next line, without transcribing its usage.
        body = gray[bottom+3:bottom+round(.26*dy), x-4:x+round(.16*dx)]
        if cv2.countNonZero(cv2.inRange(body, 122, 255)) < .004*dx*dy:
            return []

    # Controls are relative to cell pitch and the nearest screen edge.
    footer = [(round(x-.075*dx), round(h-.31*dy), round(x+.075*dx), round(h-.062*dy))
              for x in (.461*dx, w-.844*dx, w-.454*dx)]
    footer.append((round(w-1.388*dx), round(h-.56*dy), round(w-1.222*dx), round(h-.38*dy)))
    if not _clear_of_controls(gray):
        return []
    boxes = titles + footer
    bounds = []
    for group, padding in ((titles, .15), (footer, 0)):
        for x, y, right, bottom in group:
            pad = round(padding*(bottom-y))
            bounds.append((max(0, x-pad), max(0, y-pad), right+pad, bottom+pad))
    crops = [image[y:b, x:r] for x, y, r, b in bounds]
    if previous is not None:
        # Only after checking this frame's layout and conflicts, compare the
        # entire ordered batch, including crop margins, before sharing text.
        old, rows = previous()
        if (old.dtype == image.dtype and len(rows) == len(boxes)
                and all(box[0] == [x, y] and box[2] == [r, b]
                        for (box, _, _), (x, y, r, b) in zip(rows, boxes))
                and all(np.array_equal(crop, old[y:b, x:r])
                        for crop, (x, y, r, b) in zip(crops, bounds))):
            return rows
    words, _ = recognizer(crops)
    for i, label in enumerate(('收起', '干员', '编队', '零件箱'), start=len(titles)):
        name, score = words[i]
        if name.strip() != label:
            return []
        if score < .9:
            # At resized widths the full control can include trailing space.
            # Require the same word at normal confidence on its own ink.
            patch = crops[i]
            x, _, width, height = cv2.boundingRect(cv2.inRange(patch, (135,)*3, (255,)*3))
            if not height:
                return []
            pad = round(.08*height)
            focused = patch[:, max(0, x-pad):x+width+pad]
            name, score = recognizer([focused])[0][0]
            if name.strip() != label or score < .9:
                return []
        words[i] = (label, score)
    return [([[x,y],[r,y],[r,b],[x,b]], name, score)
            for (x,y,r,b), (name,score) in zip(boxes, words)]
