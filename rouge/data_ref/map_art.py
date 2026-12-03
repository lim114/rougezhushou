"""Packaged, source-bound map artwork shared by the view and recognition."""
from rouge.core.resources import DATA
from functools import lru_cache
import json

ART = DATA / 'map-art'


@lru_cache(maxsize=1)
def art_manifest():
    return json.loads((ART / 'sources.json').read_text(encoding='utf-8'))
