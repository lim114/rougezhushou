"""Compare registered anchors on worker-owned frames."""
import time, math
import cv2
import numpy as np

def payload(reference,current,snapshot,run_id,now=None,*,diagnostics=None):
    def reject(reason):
        if diagnostics is not None:diagnostics["reason"]=reason
        return None
    now=time.time()if now is None else now
    if diagnostics is not None:diagnostics['evaluated_at']=now
    if not reference or not current or not snapshot or not snapshot.get('active')or not snapshot.get('foreground_on_game'):return reject('window_not_eligible')
    if reference.get('run_id')!=run_id:return reject('run_changed')
    observation=reference['observation'];graph=observation.get('map')or{}
    if graph.get('status')!='matched'or observation.get('page')not in('exploration','node_detail'):return reject('page_or_map_unmatched')
    if diagnostics is not None:
        diagnostics.update(run_id=run_id,zone_id=graph.get('zone_id'),template_id=graph.get('template_id'))
    for frame,label,limit in ((reference,'reference',30),(current,'current',2)):
        if type(frame.get('captured_at'))not in(int,float):return reject(label+'_timestamp_invalid')
        age=now-frame['captured_at']
        if diagnostics is not None:diagnostics.update({label+'_age_s':age,label+'_captured_at':frame['captured_at']})
        if not 0<=age<=limit:return reject(label+'_expired' if label=='reference' else 'current_frame_expired')
        if tuple(frame.get('target',{}).get(k)for k in('hwnd','pid'))!=tuple(snapshot['key']):return reject('window_changed')
    source=reference['image'];image=current['image'];rect=reference.get('client_rect')
    if rect is None or rect!=current.get('client_rect')or source.shape!=image.shape:return reject('geometry_changed')
    x0,y0,x1,y1=rect;h,w=source.shape[:2]
    if not 0<=x0<x1<=w or not 0<=y0<y1<=h or(x1-x0,y1-y0)!=tuple(snapshot['physical_client'][2:]):return reject('client_bounds_invalid')
    from rouge.data_ref.run_settings import config_data
    title=config_data()['zones'].get(graph.get('zone_id'),{}).get('name')
    header=next((t for t in observation.get('texts',[])if t.get('text')==title and t.get('confidence',0)>=.85),None)
    if not header:return reject('title_missing')
    anchors=[];box=header['box'];anchors.append((int(min(p[0]for p in box)*w),int(min(p[1]for p in box)*h),int(max(p[0]for p in box)*w)+1,int(max(p[1]for p in box)*h)+1,False))
    labels=[node for node in graph.get('nodes',[])if node.get('visible')is True and node.get('label_box')]
    label_anchors=len(labels)>=3
    points=[]
    area=snapshot['logical_client']
    for node in graph.get('nodes',[]):
        center=node.get('center')
        if not isinstance(center,(list,tuple))or len(center)!=2 or any(type(v)not in(int,float)or not math.isfinite(v)for v in center):continue
        x,y=center[0]*w,center[1]*h
        if not x0<=x<x1 or not y0<=y<y1:continue
        points.append((node['id'],(x-x0)*area[0]/(x1-x0),(y-y0)*area[1]/(y1-y0)))
        if label_anchors and node.get('visible')is True and node.get('label_box'):
            box=node['label_box'];anchors.append((int(min(p[0]for p in box)*w),int(min(p[1]for p in box)*h),int(max(p[0]for p in box)*w)+1,int(max(p[1]for p in box)*h)+1,True))
        elif not label_anchors and node.get('visible')is True:anchors.append((round(x)-12,round(y)-12,round(x)+13,round(y)+13,False))
    pointer_boxes=[frame['pointer_bounds']for frame in(reference,current)if frame.get('pointer_bounds')is not None]
    occluded=[a for a in anchors[1:]if any(a[0]<b[2]and b[0]<a[2]and a[1]<b[3]and b[1]<a[3]for b in pointer_boxes)]
    anchors=[anchors[0]]+[a for a in anchors[1:]if a not in occluded]
    if diagnostics is not None:diagnostics.update(anchor_count=len(anchors),cursor_occluded_anchors=len(occluded),anchor_strategy='node_labels'if label_anchors else'exact_legacy_centers')
    if len(anchors)<4:return reject('anchors_insufficient')
    for x,y,u,v,label in anchors:
        if not 0<=x<u<=w or not 0<=y<v<=h:return reject('anchor_pixels_changed')
        before,after=source[y:v,x:u],image[y:v,x:u]
        if np.array_equal(before,after):continue
        if not label:return reject('anchor_pixels_changed')
        # Only current OCR-confirmed labels use structural matching. Animated
        # icon centers are not static controls. Position, title, window and the
        # original30s/2s freshness limits still have to agree independently.
        a=cv2.cvtColor(before,cv2.COLOR_BGR2GRAY).astype(np.float32);b=cv2.cvtColor(after,cv2.COLOR_BGR2GRAY).astype(np.float32)
        # Remove slow background glow while retaining same-position lettering.
        a-=cv2.GaussianBlur(a,(0,0),2);b-=cv2.GaussianBlur(b,(0,0),2)
        correlation=float(cv2.matchTemplate(b,a,cv2.TM_CCOEFF_NORMED)[0,0])
        contrast=float(b.std()/max(1.,a.std()))
        if diagnostics is not None:diagnostics['label_min_correlation']=min(diagnostics.get('label_min_correlation',1.),correlation)
        if not math.isfinite(correlation)or correlation<.99 or not .9<=contrast<=1.1:
            return reject('anchor_pixels_changed')
    if diagnostics is not None:diagnostics['reason']='eligible'
    return {'graph':graph,'points':points,'rect':area,'scope':'fresh_pixels_registered_map'}
