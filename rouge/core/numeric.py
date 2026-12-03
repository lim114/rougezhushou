"""Numeric operations with an explicit representation."""
import math
import struct


def float32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


_Q32=1<<32


class NativeNumberError(ValueError):
    """The input cannot be represented by the native numeric format."""


def _single(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
        raise NativeNumberError('费用计算参数需要有限数值。')
    try:return float32(value)
    except (OverflowError,struct.error) as exc:raise NativeNumberError('费用计算参数超出原生数值范围。') from exc


def _fp(value):
    scaled=_single(_single(value)*_Q32)
    if not math.isfinite(scaled) or not -(1<<63)<=scaled<(1<<63):
        raise NativeNumberError('费用计算参数超出原生FP范围。')
    return int(scaled)


def _fp_product(left,right):
    raw=(left*right)>>32
    if not -(1<<63)<=raw<(1<<63):
        raise NativeNumberError('费用叠加超出原生FP范围。')
    return raw
