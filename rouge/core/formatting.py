import math


def number(value):
    return format(value, 'g') if type(value) in (int, float) and math.isfinite(value) else '未知'
