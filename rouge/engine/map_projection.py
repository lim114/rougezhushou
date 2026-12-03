"""Fixed-bitmap ground-plane references, gated by image and grid identity."""
from rouge.data_ref.map_geometry import finite_coordinate, matches_ground_source
from rouge.data_ref.knowledge_store import cached_table, data_json
import math
from dataclasses import dataclass


@cached_table
def projection_data():
    return data_json('battle-map-projections')


def _transform(matrix,x,y):
    if not finite_coordinate(x) or not finite_coordinate(y):return None
    divisor=matrix[6]*x+matrix[7]*y+matrix[8]
    if not math.isfinite(divisor) or abs(divisor)<1e-12:return None
    point=((matrix[0]*x+matrix[1]*y+matrix[2])/divisor,
        (matrix[3]*x+matrix[4]*y+matrix[5])/divisor)
    return point if all(math.isfinite(v) for v in point) else None


@dataclass(frozen=True)
class FixedMapProjection:
    matrix:tuple
    inverse:tuple
    rows:int
    cols:int
    width:int
    height:int
    tolerance_px:float

    def project(self,cell):
        """Return source pixels; invalid/out-of-grid positions stay unmapped."""
        if not isinstance(cell,dict):return None
        r,c=cell.get('row'),cell.get('col')
        if not finite_coordinate(r) or not finite_coordinate(c):return None
        if not (-.5<=r<=self.rows-.5 and -.5<=c<=self.cols-.5):return None
        return _transform(self.matrix,c,r)

    def cell_at(self,x,y):
        """Invert the ground reference. The right/bottom border is exclusive."""
        if not finite_coordinate(x) or not finite_coordinate(y) or not (0<=x<self.width and 0<=y<self.height):return None
        position=_transform(self.inverse,x,y)
        if position is None:return None
        c,r=position
        if not (-.5<=r<self.rows-.5 and -.5<=c<self.cols-.5):return None
        return {'row':math.floor(r+.5),'col':math.floor(c+.5)}


def projection_for(stage,image_sha256,image_size):
    """A stale image, alias, level, or geometry must never inherit a transform."""
    if not stage:return None
    data=projection_data();binding=data['stages'].get(stage['id'])
    if not binding:
        from rouge.engine.fixed_landmark_mapping import direct_reference_for
        return direct_reference_for(stage,image_sha256,image_size)
    calibration=data['calibrations'][binding['calibration']]
    if not matches_ground_source(stage,binding,calibration,image_sha256,image_size):return None
    return FixedMapProjection(tuple(calibration['matrix']),tuple(calibration['inverse']),
        calibration['rows'],calibration['cols'],calibration['width'],calibration['height'],calibration['tolerance_px'])
