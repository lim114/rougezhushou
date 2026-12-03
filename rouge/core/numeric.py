"""Numeric operations with an explicit representation."""
import struct


def float32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]
