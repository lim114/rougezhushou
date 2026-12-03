
from numbers import Real
import hashlib
import json
import math

def grid_digest(stage):
    layout=stage['map']
    tile_types={}
    for i in {index for row in layout for index in row}:
        tile=stage['tiles'][i]
        tile_types[i]={k:tile.get(k) for k in ('tileKey','heightType','buildableType','passableMask')}
    grid=[[tile_types[i] for i in row] for row in layout]
    return hashlib.sha256(json.dumps(grid,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def finite_coordinate(value):
    return isinstance(value,Real) and not isinstance(value,bool) and math.isfinite(value)


def matches_ground_source(stage,binding,reference,image_sha256,image_size):
    image=stage['image']
    if binding['level_sha256']!=stage['level_source']['sha256'] or binding['image_file']!=image['file']:
        return False
    if image_sha256!=image['sha256'] or image_sha256!=reference['bitmap_sha256']:
        return False
    size=tuple(image_size)
    return (size==(reference['width'],reference['height']) and size==(image['width'],image['height'])
            and (len(stage['map']),len(stage['map'][0]))==(reference['rows'],reference['cols'])
            and grid_digest(stage)==reference['grid_sha256'])
