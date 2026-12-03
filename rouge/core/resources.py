"""Installed public resources, independent of the working directory."""
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
PROJECT = PACKAGE.parent
DATA = PACKAGE / 'data'
