"""Shared combat clocks, attributes and cycle rules."""

from dataclasses import dataclass


@dataclass(frozen=True)
class UnresolvedPhase:
    note: str
    reset_initial: bool
    incomplete: bool
