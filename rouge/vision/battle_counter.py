"""Locate the orange enemy reticle and blue/white tower before reading their gap."""

import re

import cv2
import numpy as np


def read_counter(image, engine):
    h, w = image.shape[:2]
    band = image[: round(h * 0.12), w // 4 : 3 * w // 4]
    hsv = cv2.cvtColor(band, cv2.COLOR_BGR2HSV)
    orange = cv2.inRange(hsv, (5, 140, 150), (26, 255, 255))
    blue = cv2.inRange(hsv, (86, 115, 120), (113, 255, 255))
    white = cv2.inRange(hsv, (0, 0, 185), (180, 66, 255))
    size = max(2, round(w / 360))
    joined = cv2.dilate(orange, np.ones((size, size), np.uint8))
    slots = []
    for x, y, width, height, _ in cv2.connectedComponentsWithStats(joined)[2][1:]:
        if not (
            0.019 * w <= width <= 0.041 * w and 0.50 * width <= height <= 1.25 * width
        ):
            continue
        cx, cy = x + width / 2, y + height / 2
        unit = width / 68

        def region(mask, left, right, half):
            return mask[
                max(0, round(cy - half * unit)) : round(cy + half * unit),
                max(0, round(cx + left * unit)) : round(cx + right * unit),
            ]

        if all(
            cv2.countNonZero(region(mask, a, b, 20)) > minimum * unit**2
            for mask, a, b, minimum in (
                (blue, 225, 246, 22),
                (white, 246, 266, 210),
                (blue, 266, 287, 22),
            )
        ):
            slots.append(region(white, 42, 171, 26))
    if len(slots) != 1:
        return None
    digits = cv2.findNonZero(slots[0])
    if digits is None:
        return None
    x, y, width, height = cv2.boundingRect(digits)
    crop = slots[0][y : y + height, x : x + width]
    pad = max(2, height // 4)
    crop = cv2.copyMakeBorder(crop, pad, pad, pad, pad, cv2.BORDER_CONSTANT)
    rows, _ = engine(
        cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR), use_cls=False, use_det=False
    )
    if not rows or len(rows) != 1:
        return None
    text, score = rows[0][-2:]
    match = re.fullmatch(r"([0-9]+)/([0-9]+)", text.replace(" ", ""))
    if not match or not score >= 0.90:
        return None
    killed, total = map(int, match.groups())
    if total == 0 or killed > total:
        return None
    return dict(killed=killed, total=total, confidence=float(score))


def bind_battle(previous, observation, frame):
    """Only an observed detail can arm a notification. Never reuse a browsed archive."""
    target = frame.get("target")
    if not target:
        return None
    sample = observation["_sampling"]
    source = (
        frame["run_id"],
        target["hwnd"],
        target["pid"],
        sample["epoch"],
        sample["generation"],
    )
    page = observation["page"]
    if page == "node_detail":
        sid = observation.get("battle_stage_id")
        if not sid:
            return None
        return dict(
            source=source,
            sid=sid,
            title=observation["stage"]["name"],
            entered=observation["captured_at"],
        )
    if (
        not previous
        or previous["source"] != source
        or page not in ("unknown", "battle")
    ):
        return None
    if page == "battle":
        observation["battle_detail"] = previous
    return previous
