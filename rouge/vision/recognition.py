"""Visible observations only. OCR confidence is not a hidden-node probability."""
import time,json
from copy import deepcopy
import numpy as np
import cv2
from rouge.data_ref.catalog import catalog, stage_previews
from rouge.vision.operator_recognition import read_operator, refine_training_texts,read_module_page
from rouge.vision.run_recognition import read_run
from rouge.vision.viewport import prepare_frame,map_evidence
from rouge.vision.battle_counter import read_counter
from rouge.vision.map_recognition import read_map
from rouge.vision.recognition_cache import ExactImageCache,CachedOCR
from rouge.vision.node_events import read_node_content,annotate_map_content
from rouge.vision.dynamic_ocr import DynamicOCR,normalize_regions
from rouge.vision.anchors import units
from rouge.vision.recognition_priority import yield_to_current

def node_names():
    return {'未知的凶戾', '未知的诡秘'} | {
        value['name'] for value in catalog().get('node_types', {}).values()}

def refine_map_texts(image,texts,nodes,engine):
    """A sparse coarse pass triggers overlapping OCR tiles around actual labels."""
    h,w=image.shape[:2]
    font=float(np.median([(max(p[1] for p in n['box'])-min(p[1] for p in n['box']))*h for n in nodes]))
    xs=[p[0]*w for n in nodes if not n.get('detail_panel_label') for p in n['box']]
    ys=[p[1]*h for n in nodes if not n.get('detail_panel_label') for p in n['box']]
    if not xs:return texts
    x0=max(0,round(min(xs)-font*14));x1=min(w,round(max(xs)+font*14))
    y0=max(0,round(min(ys)-font*6));y1=min(h,round(max(ys)+font*4))
    extra=[]
    centers_by_text = {}
    x_tolerance, y_tolerance = font / w, font / h
    # Tiles cover the discovered area; their positions are not field coordinates.
    for left in range(x0,x1,1000):
        right=min(x1,left+1100);roi=image[y0:y1,left:right]
        if not roi.size:continue
        raw,_=engine(roi)
        for box,text,score in raw or []:
            record={'text':text.replace(' ',''),'confidence':float(score),
                    'box':[[(float(x)+left)/w,(float(y)+y0)/h] for x,y in box]}
            cx=sum(p[0] for p in record['box'])/4;cy=sum(p[1] for p in record['box'])/4
            centers = centers_by_text.setdefault(record['text'], [])
            if any(abs(x-cx) < x_tolerance and abs(y-cy) < y_tolerance for x,y in centers):
                continue
            centers.append((cx,cy))
            extra.append(record)
        if right == x1:
            break
    kept=[t for t in texts if not (x0/w<sum(p[0] for p in t['box'])/4<x1/w
                                   and y0/h<sum(p[1] for p in t['box'])/4<y1/h)]
    return kept+extra

class ScreenReader:
    def __init__(self, *, cache_enabled=True,page_routing_enabled=True,page_ocr_enabled=True,backend=None):
        self.backend = backend
        self._engine = None
        self._frame_ocr = None
        self.cache_enabled = cache_enabled
        self.page_routing_enabled=page_routing_enabled
        self.page_ocr_enabled=page_ocr_enabled
        self._page_ocr=None
        self._discovery_ocr=None
        self._page_router=None;self._page_route_age=0;self._page_route_retry_after=0
        self._page_verified_identity=None
        self._last_frame = self._last_rect = self._last_result = None
        self._last_context = None
        self._last_hud_source = None
        self._gold_layout = None
        self._page_results = ExactImageCache(max_bytes=32*1024*1024, max_entries=3) if cache_enabled else None
        self._icon_cache = ExactImageCache(max_bytes=2*1024*1024,max_entries=8) if cache_enabled else None

    def warmup(self):
        if self._engine is None:
            from rouge.vision.ocr_engine import create_engine
            self._engine = create_engine(backend=self.backend)
            if self.cache_enabled: self._engine = CachedOCR(self._engine)
            if self.cache_enabled and self.page_ocr_enabled:
                from rouge.vision.page_ocr import PageOCR
                self._discovery_ocr=PageOCR(self._engine,reuse_text_rows=True,max_entries=256)
            self._frame_ocr=DynamicOCR(self._engine,discovery_engine=self._discovery_ocr) if self.cache_enabled else self._engine

    def fork(self):
        """Copy a completed reader; only inference sessions share model weights.

        Called by the scheduler after completion, never while this reader runs.
        Native sessions own their concurrent requests. Page state, thresholds,
        preprocessors, decoded results and all mutable caches remain independent.
        """
        memo = {}
        if self._engine is not None:
            provider = self._engine.engine if isinstance(self._engine, CachedOCR) else self._engine
            for session in (provider.text_det.infer, provider.text_cls.infer, provider.text_rec.session):
                memo[id(session)] = session
        if self._page_router is not None:
            memo[id(self._page_router.matcher)] = self._page_router.matcher.clone()
        result = deepcopy(self, memo)
        # A clone has new Python object identities but the exact same model,
        # preprocessing and decoding configuration as its completed source.
        for page in (result._page_ocr, result._discovery_ocr):
            if page is not None and page._context is not None:
                page._context = page._configuration()
        return result

    def read(self, image, *, client_rect=None,run_context=None,on_hud=None,hud_source=None,on_gold_reference=None,on_map=None,on_held_names=None,detection=None,prepared_text=None):
        started = time.perf_counter()
        if image is None or image.size == 0:
            raise ValueError('没有有效画面。')
        rect = tuple(client_rect) if client_rect is not None else None
        if run_context is None:context=None
        else:
            from rouge.data_ref.run_settings import confirmed_config
            fields={'value','modeDifficulty','id','name','level','usage','effect_verified','source'}
            context=json.dumps({'run_id':run_context.get('run_id'),
                'config':{key:{k:v for k,v in record.items() if k in fields}
                          for key,record in confirmed_config(run_context).items()}},sort_keys=True,ensure_ascii=False)
        hud_identity = (hud_source, (run_context or {}).get('run_id'))
        previous = self._last_frame
        same_source = (self.cache_enabled and previous is not None and rect == self._last_rect
                       and hud_identity == self._last_hud_source and image.shape == previous.shape
                       and image.dtype == previous.dtype)
        if same_source and context == self._last_context and np.array_equal(image, previous):
            result = deepcopy(self._last_result)
            result['observed_at'] = time.time()
            result['performance'] = {'reuse': 'exact_frame', 'total_ms': (time.perf_counter()-started)*1000,
                'icon_cache_hits': 0, 'ocr_cache_hits': 0, 'stages_ms': {}}
            return result
        icon_hits = self._icon_cache.hits if self._icon_cache else 0
        ocr_hits = self._engine.cache.hits if isinstance(self._engine,CachedOCR) else 0
        gold_seed = None
        if on_hud is not None and same_source:
            gold_seed = self._gold_layout or self._last_result
        def map_ready(observation):
            observation['performance']['total_ms']=(time.perf_counter()-started)*1000
            on_map(observation)
        def recognize():
            return self._read(image, client_rect=client_rect, run_context=run_context, on_hud=on_hud, gold_seed=gold_seed,
                              on_gold_reference=on_gold_reference,on_map=map_ready if on_map is not None else None,
                              on_held_names=on_held_names, detection=detection,prepared_text=prepared_text)
        page_return = False
        if self.cache_enabled and image.nbytes <= self._page_results.max_bytes:
            hits = self._page_results.hits
            result = self._page_results.call(image, (rect, hud_identity, context), recognize)
            page_return = self._page_results.hits > hits
        else:
            result = recognize()
        if page_return:
            result['observed_at'] = time.time()
            result['performance'] = {'stages_ms': {}}
        result['performance'].update(reuse='exact_page_return' if page_return else 'none',total_ms=(time.perf_counter()-started)*1000,
            icon_cache_hits=self._icon_cache.hits-icon_hits if self._icon_cache else 0,
            ocr_cache_hits=self._engine.cache.hits-ocr_hits if isinstance(self._engine,CachedOCR) else 0)
        self._gold_layout = None
        if self.cache_enabled and image.nbytes <= 32*1024*1024:
            if same_source and on_hud is not None:
                from rouge.vision.hud_gold_preview import layout_across_partial_hud
                self._gold_layout = layout_across_partial_hud(self._last_result, result)
            # HUD previews always compare against the most recently returned
            # page, including an exact return from the bounded page cache.
            self._last_frame = image.copy()
            self._last_rect = rect
            self._last_context = context
            self._last_hud_source = hud_identity
            self._last_result = deepcopy(result)
        else:
            self._last_frame = self._last_rect = self._last_result = None
            self._last_context = None
        return result

    def _classify_page(self, image):
        from rouge.vision.page_features import PageFeatureRouter
        if self._page_router is None:
            self._page_router = PageFeatureRouter()
        return self._page_router.classify(image)

    def _read(self, image, *, client_rect=None,run_context=None,on_hud=None,gold_seed=None,on_gold_reference=None,on_map=None,on_held_names=None,detection=None,prepared_text=None):
        timings = {}
        mark = time.perf_counter()
        def elapsed(name):
            nonlocal mark
            now = time.perf_counter()
            timings[name] = timings.get(name,0.0)+(now-mark)*1000
            yield_to_current()
            mark = time.perf_counter()
        self.warmup()
        elapsed('initialization')
        source_image = image
        image,viewport=prepare_frame(image,client_rect)
        native_content = None
        if viewport['scale'] > 1:
            left, top, right, bottom = viewport['content_rect']
            native_content = source_image[top:bottom, left:right]
        elapsed('viewport')
        counter = read_counter(image, self._engine)
        if counter:
            elapsed('battle_counter')
            return dict(observed_at=time.time(), page='battle', battle_counter=counter,
                        size=viewport['source_size'], viewport=viewport, texts=[], nodes=[],
                        stage=None, drop_estimate=None, operator=None, run=None, node_content=None,
                        map=None, limitations=[], performance={'stages_ms': timings})
        def preview_gold():
            from rouge.vision.hud_gold_preview import read_gold_preview, read_initial_gold
            previous_run = (gold_seed or {}).get('run') or {}
            if gold_seed is not None and (gold_seed is self._gold_layout or previous_run.get('page') == 'run_map'):
                prior = None if gold_seed is self._gold_layout else self._last_frame
                gold = read_gold_preview(source_image, prior, gold_seed, viewport, self._engine)
            else:
                gold = read_initial_gold(image if native_content is None else native_content, self._engine)
            if gold is not None:
                on_hud({'gold': gold})
            elapsed('local_gold')
        # The visual router owns no OCR session. Publish gold on the reader
        # thread while it locates controls in this same analysis frame.
        visual_work = None
        prepared = prepared_text is not None and isinstance(self._frame_ocr, DynamicOCR)
        if on_hud is not None and image.ndim == 3 and image.shape[2] == 3 and image.dtype == np.uint8:
            if self.backend == 'openvino-gpu' and self.page_routing_enabled and not prepared:
                from concurrent.futures import ThreadPoolExecutor
                with ThreadPoolExecutor(max_workers=1, thread_name_prefix='rouge-page-controls') as pool:
                    visual_work = pool.submit(self._classify_page, image)
                    preview_gold()
            else:
                preview_gold()
        routing={'strategy':'full_discovery','candidates':[],'visual_ms':0.,
                 'fallback_reason':'disabled' if not self.page_routing_enabled else None}
        regions=None;page_identity=None;force_discovery=False;page_batches=False
        if prepared:
            # Full-frame OCR is already running for the selected capture. A
            # visual region plan cannot reduce that work. read_prepared checks
            # the model configuration and exact pixels before using its rows.
            force_discovery = True
            routing['strategy'] = 'settling_full_discovery'
        elif self.page_routing_enabled:
            try:
                plan = visual_work.result() if visual_work is not None else self._classify_page(image)
                routing.update(candidates=[c['page'] for c in plan['candidates']],
                    visual_ms=plan['elapsed_ms'],fallback_reason=plan['fallback_reason'])
                routing['feature_reuse']=plan.get('feature_reuse','none')
                if plan['specialized'] and len(plan['candidates'])==1:
                    candidate=plan['candidates'][0]
                    # Quantize outward from current visual anchors, rather than
                    # stored screenshot coordinates. Minor affine jitter does
                    # not repeatedly discard an otherwise identical domain.
                    domain=normalize_regions([[np.floor(x0/16)*16,np.floor(y0/16)*16,
                        np.ceil(x1/16)*16,np.ceil(y1/16)*16]
                        for x0,y0,x1,y1 in candidate['regions']],image.shape[:2])
                    page_identity=(candidate['page'],image.shape,image.dtype.str,domain)
                    if self.page_ocr_enabled and domain is not None:
                        from rouge.vision.page_ocr import PageOCR
                        if self._page_ocr is None or getattr(self._page_ocr,'engine',self._engine) is not self._engine:
                            self._page_ocr=PageOCR(self._engine,cache_enabled=self.cache_enabled)
                        page_batches=self._page_ocr._supported()
                    if page_batches:
                        # The visual candidate chooses current region priority.
                        # Full current DET boxes and exterior text still return,
                        # so first entry need not OCR the frame twice for trust.
                        regions=domain
                        routing.update(strategy='visual_region_ocr',fallback_reason=None)
                    elif not self.cache_enabled:
                        routing['fallback_reason']='cache_disabled'
                        force_discovery=True
                    elif self._page_verified_identity!=page_identity or domain is None:
                        routing['fallback_reason']='page_initial_discovery'
                        force_discovery=True
                    elif self._page_route_retry_after:
                        routing['fallback_reason']='semantic_retry_backoff'
                    elif self._page_route_age>=8:
                        routing['fallback_reason']='periodic_full_discovery';force_discovery=True
                    else:
                        regions=domain
                        routing.update(strategy='page_regions',fallback_reason=None)
            except (cv2.error,ValueError,OSError) as error:
                routing['fallback_reason']='visual_unavailable:'+type(error).__name__
        if self._page_route_retry_after:self._page_route_retry_after-=1
        elapsed('page_features')
        detection_options = {'detection': detection} if detection is not None else {}
        if page_batches:
            raw,_=self._page_ocr.read(image,regions=regions,**detection_options)
            if isinstance(self._frame_ocr,DynamicOCR):
                # PageOCR has current full-frame detection and exact original
                # recognition batches. Preserve that complete baseline when
                # its pixel/geometry identity still matches this analysis
                # frame; interpreted page facts are never carried forward.
                from rouge.vision.page_ocr import frame_signature
                metrics=self._page_ocr.metrics
                complete=all(metrics.get(key) is True for key in
                    ('full_frame_input','full_detection','full_text_coverage','complete_current_texts'))
                seed_image=image.copy() if complete else None
                signature=frame_signature(seed_image)
                geometry=metrics.get('raw_frame_size')==[image.shape[1],image.shape[0]]
                matches=getattr(self._page_ocr,'complete_frame_matches',None)
                exact=callable(matches) and matches(seed_image) is True
                if complete and signature is not None and geometry and exact and metrics.get('frame_signature')==signature:
                    self._frame_ocr.seed_full_frame(seed_image,raw)
                else:
                    self._frame_ocr.image=None;self._frame_ocr.raw=[]
                    self._frame_ocr.regions=None;self._frame_ocr.age=0
                self._frame_ocr.metrics=dict(metrics)
            release=getattr(self._page_ocr,'release_frame_snapshot',None)
            if callable(release):release()
        elif isinstance(self._frame_ocr,DynamicOCR):
            from rouge.vision.page_detection import InventoryPreparation
            if isinstance(prepared_text, InventoryPreparation):
                if on_held_names is not None:
                    names = prepared_text.preview(image, self._discovery_ocr)
                    if names:
                        on_held_names(names)
                prepared_text = prepared_text.text
            if prepared_text is not None:detection_options['prepared_text']=prepared_text
            raw,_=self._frame_ocr(image,regions=regions,seed_from_full=True,
                force_discovery=force_discovery,guard_outside=regions is not None,**detection_options)
        else:raw,_=self._frame_ocr(image)
        if not page_batches and regions is not None and isinstance(self._frame_ocr,DynamicOCR) and self._frame_ocr.regions is None:
            regions=None
            reason=('page_outside_regions_changed' if
                self._frame_ocr.metrics.get('outside_page_regions_changed') else 'page_changed_area_full')
            routing.update(strategy='full_discovery',fallback_reason=reason)
        elapsed('full_ocr')
        complete = self._page_ocr.metrics.get('complete_current_texts') is True if page_batches else regions is None
        result=self._interpret(image,viewport,raw,elapsed,timings,run_context=run_context,native_content=native_content,
                               on_hud=on_hud if complete else None, on_gold_reference=on_gold_reference if complete else None,
                               on_map=on_map if complete else None, on_held_names=on_held_names if complete else None)
        page_matches = page_identity is not None and specialized_observation_valid(result, page_identity[0])
        if page_batches:
            result['performance']['ocr']=dict(self._page_ocr.metrics)
            coverage_verified=self._page_ocr.metrics.get('complete_current_texts') is True
            routing['semantic_verified']=coverage_verified and page_matches
            # Every current detector box has already been read. Rejecting an
            # incomplete/conflicting page hint must not repeat that same OCR.
            if not coverage_verified:
                routing.update(strategy='full_discovery',fallback_reason=
                    self._page_ocr.metrics.get('fallback_reason','region_coverage_unverified'))
            elif not routing['semantic_verified']:
                routing.update(strategy='full_discovery',
                    fallback_reason='semantic_validation_failed_complete_text')
                self._page_route_retry_after=2
        elif regions is not None and not page_matches:
            # Never accept a guessed page or an incomplete specialized read.
            # Start fresh over the whole current frame, not prior-page values.
            routing.update(strategy='full_discovery',fallback_reason='semantic_validation_failed')
            self._page_route_retry_after=2
            if isinstance(self._frame_ocr,DynamicOCR):raw,_=self._frame_ocr(image,regions=None,force_discovery=True)
            else:raw,_=self._frame_ocr(image)
            elapsed('fallback_full_ocr')
            result=self._interpret(image,viewport,raw,elapsed,timings,run_context=run_context,on_hud=on_hud,native_content=native_content,
                                   on_gold_reference=on_gold_reference,on_map=on_map,on_held_names=on_held_names)
            page_matches = specialized_observation_valid(result, page_identity[0])
        self._page_route_age=self._page_route_age+1 if routing['strategy']=='page_regions' else 0
        self._page_verified_identity = page_identity if page_matches else None
        result['performance']['routing']=routing
        return result

    def _interpret(self,image,viewport,raw,elapsed,timings,*,run_context=None,on_hud=None,on_gold_reference=None,native_content=None,on_map=None,on_held_names=None):
        h, w = image.shape[:2]
        texts = [{'text': text.replace(' ', ''), 'confidence': float(score),
                  'box': [[float(x)/w, float(y)/h] for x,y in box]} for box,text,score in (raw or [])]
        known_nodes=node_names();stages_by_name={}
        for identity,entry in catalog()['stages'].items():stages_by_name.setdefault(entry['name'],[]).append((identity,entry))
        nodes = []
        for record in texts:
            # This font repeatedly reads 戾 as 房 on captured maps. Preserve
            # raw OCR and only normalize the exact known placeholder spelling.
            label_text = {'未知的凶房': '未知的凶戾', '未知的诡利': '未知的诡秘'}.get(record['text'], record['text'])
            if label_text in known_nodes and record['confidence'] >= .7:
                nodes.append({'type': label_text, 'box': record['box'], 'confidence': record['confidence'],
                              'hidden': label_text.startswith('未知'), 'prediction': None})
        stage = None
        for record in texts:
            if record['confidence'] < .8:
                continue
            matches = stages_by_name.get(record['text'],[])
            if matches:
                sid, s = matches[0]
                stage = {'id': sid if len(matches) == 1 else None, **s, 'confidence': record['confidence'],
                         'variants': [{'id': k, **v, 'preview': stage_previews().get(k)} for k,v in matches]}
                break
        all_text = '\n'.join(t['text'] for t in texts)
        detail = '敌方情报' in all_text and '地图' in all_text
        if detail and stage:
            title=next(t for t in texts if t['text']==stage['name'])
            ux,uy=units(image,title,35.2)
            tx=sum(p[0] for p in title['box'])/4;ty=sum(p[1] for p in title['box'])/4
            labels=[t for t in texts if t['confidence']>=.95 and t['text'] in ('作战','紧急作战')
                and abs(sum(p[0] for p in t['box'])/4-tx)<.20*ux
                and 0<ty-sum(p[1] for p in t['box'])/4<.10*uy]
            for node in nodes:
                if any(node['box']==t['box'] for t in labels):node['detail_panel_label']=True
            if len(labels)==1:
                difficulty='FOUR_STAR' if labels[0]['text']=='紧急作战' else 'NORMAL'
                variants=[v for v in stage['variants'] if v['difficulty']==difficulty]
                if len(variants)==1:
                    stage['visible_variant_id']=variants[0]['id']
                    stage['variant_source']='节点详情标题的'+labels[0]['text']+'标签'
        page = 'node_detail' if detail and stage else 'exploration' if nodes else 'unknown'
        elapsed('visible_labels')
        training_labels = {'信赖值','潜能','精英化'}.intersection(t['text'] for t in texts)
        if len(training_labels) >= 2:
            texts=refine_training_texts(image,texts,self._engine)
        operator=read_operator(image,texts,icon_cache=self._icon_cache,engine=self._engine)
        if operator:page='operator_detail'
        else:
            operator=read_module_page(image,texts)
            if operator:page='operator_module'
        elapsed('operator')
        expanded = any(t['text'] == '收起' and t['confidence'] >= .9 for t in texts)
        map_reference = None
        if on_gold_reference is not None and not expanded:
            def map_reference(gold):
                from copy import copy
                from rouge.vision.hud_gold_preview import LABELS
                wanted = (*LABELS, str(gold['value']))
                seed = {'page': page, 'viewport': viewport,
                        'texts': deepcopy([row for row in texts if row['text'] in wanted]),
                        'run': {'page': 'run_map', 'resources': {'gold': dict(gold)}}}
                map_evidence(seed['texts'], viewport)
                # The preview uses the upright line recognizer and its existing
                # model session, without sharing the full reader's result caches.
                provider = self._engine.engine if isinstance(self._engine, CachedOCR) else self._engine
                on_gold_reference(seed, copy(provider))
        from rouge.vision.player_shop_hover import shop_snapshot
        shop=shop_snapshot(raw,image.shape,image=image,engine=self._engine,allow_unread=True)
        def refine_graph(graph,map_run):
            if graph['status']!='insufficient' or len(nodes)<3:
                return graph,texts,nodes
            refined=refine_map_texts(image,texts,nodes,self._engine)
            found=[]
            title = next((t for t in refined if t['text'] == stage['name']), None) if stage and detail else None
            if title:
                tx, ty = (sum(p[i] for p in title['box']) / 4 for i in (0, 1))
                ux, uy = units(image, title, 35.2)
            for t in refined:
                name={'未知的凶房':'未知的凶戾','未知的诡利':'未知的诡秘'}.get(t['text'],t['text'])
                if name in known_nodes and t['confidence']>=.7:
                    n={'type':name,'box':t['box'],'confidence':t['confidence'],
                       'hidden':name.startswith('未知'),'prediction':None}
                    if title and abs(sum(p[0] for p in t['box'])/4-tx)<.20*ux and 0<ty-sum(p[1] for p in t['box'])/4<.10*uy:
                        n['detail_panel_label']=True
                    found.append(n)
            refined_map=read_map(image,refined,found,map_run)
            if refined_map['status']=='matched':
                return refined_map,refined,found
            return graph,texts,nodes
        early_result=None
        def publish_result(config):
            early_map,map_texts,map_nodes=early_result
            content=read_node_content(image,texts,page,stage,nodes)
            progress=deepcopy({'page':page,'size':viewport['source_size'],'texts':map_texts,'nodes':map_nodes,
                'stage':stage,'map':early_map,'map_config':config,'run':None,'operator':None,'node_content':content,'limitations':[]})
            annotate_map_content(progress['map'],progress['node_content'])
            map_evidence(progress,viewport)
            progress['viewport']=dict(viewport)
            progress['performance']={'stages_ms':dict(timings)}
            on_map(progress)
        def publish_map(config):
            nonlocal early_result
            graph=read_map(image,texts,nodes,{'config':config})
            early_result=(graph,texts,nodes)
            if graph['status']=='matched':
                publish_result(config)

        def finish_sparse_map(config):
            nonlocal early_result
            if early_result[0]['status']=='insufficient':
                early_result=refine_graph(early_result[0],{'config':config})
                if early_result[0]['status']=='matched':
                    publish_result(config)
        early=(on_map is not None and not expanded and not shop and page in ('exploration','node_detail'))
        run=read_run(image,texts,self._engine,icon_cache=self._icon_cache,run_context=run_context,
                     on_hud=on_hud,on_map_gold=map_reference,native_content=native_content,gpu_icons=self.backend=='openvino-gpu',
                     on_map_config=publish_map if early else None,after_map_hud=finish_sparse_map if early else None,
                     on_held_names=on_held_names if expanded and not shop else None)
        elapsed('run')
        if shop:
            run=run or {'page':'shop','operators':[],'relics':{'ids':[],'icons':[],'count':None,'source':'unread'}}
            run['shop']=shop;page='shop'
        if run and run['page']=='run_roster':page='run_roster'
        elif run and expanded:page='run_relics'
        content=read_node_content(image,texts,page,stage,nodes)
        if content and content['kind']=='event' and page=='unknown':page='node_event'
        if content and run is None:
            run={'page':'node_event','operators':[],
                 'relics':{'ids':[],'icons':[],'count':None,'source':'unread'}}
        elapsed('node_content')
        result={'observed_at': time.time(), 'page': page, 'size': viewport['source_size'], 'texts': texts,
                'nodes': nodes, 'stage': stage, 'drop_estimate': None,'operator':operator,'run':run,'node_content':content,
                'limitations': ['隐藏节点尚未预测；掉落概率尚未计算。', '战斗地图视觉识别待开发；敌人列表是本地关卡候选，属性未套用本局修正。']}
        if page == 'node_detail':
            titles = {t['text'] for t in texts if t['confidence'] >= .8 and t['text'] in stages_by_name}
            if titles == {stage['name']} and stage['confidence'] >= .9:
                result['battle_stage_id'] = stage.get('visible_variant_id') or stage['id']
        if page in ('exploration','node_detail'):
            graph,map_texts,map_nodes=early_result if early_result is not None else refine_graph(read_map(image,texts,nodes,run),run)
            result.update(map=graph,texts=map_texts,nodes=map_nodes)
            if map_texts is not texts and isinstance(self._frame_ocr,DynamicOCR):
                self._frame_ocr.raw=[[[[p[0]*w,p[1]*h] for p in t['box']],t['text'],t['confidence']] for t in map_texts]
        else:
            result['map']=None
        annotate_map_content(result['map'],content)
        elapsed('map')
        if result['map'] and result['map']['status']=='matched':
            result['limitations'][0] = '隐藏节点提供社区约束候选，不是实际揭示或概率；掉落概率尚未计算。'
        map_evidence(result,viewport)
        if run and result['map']: run['map'] = result['map']
        # Attach shared objects after remapping, so coordinates are transformed once.
        if run and content: run['node_content'] = result['node_content']
        result['viewport']=viewport
        elapsed('evidence')
        result['performance'] = {'stages_ms':timings,
            'ocr':dict(self._frame_ocr.metrics) if isinstance(self._frame_ocr,DynamicOCR)
                  else {'mode':'full_discovery','pixels':h*w,'regions':1}}
        return result


def specialized_observation_valid(result,page):
    """Visual anchors schedule work; only current semantic readers accept it."""
    if page=='run_owned_popup':
        # The popup remains a run-roster observation. Its static controls do
        # not establish the selected owner, count, or completeness of buffs.
        if not specialized_observation_valid(result,'run_roster'):return False
        run=result['run'];selected=run.get('selected_operator')
        members=[member for member in run['operators']
                 if isinstance(member,dict) and member.get('id')==selected]
        if not selected or len(members)!=1:return False
        member=members[0];buffs=member.get('recipient_buffs')
        if not isinstance(buffs,dict):return False
        if (member.get('scope')!='run' or buffs.get('operator_id')!=selected
                or not member.get('name') or buffs.get('operator_name')!=member['name']
                or buffs.get('source')!='owned_operator_buff_popup'
                or type(buffs.get('count')) is not int or buffs['count']<=0):return False
        for key in ('header_evidence','popup_evidence'):
            evidence=buffs.get(key)
            if not isinstance(evidence,dict) or not evidence.get('box'):return False
        # A partial body is still attributable; retain its unknown entries.
        return True
    if page=='run_roster':
        run=result.get('run')
        return (result.get('page')=='run_roster' and isinstance(run,dict)
                and run.get('page')=='run_roster' and isinstance(run.get('operators'),list)
                and bool(run['operators']) and result.get('operator') is None
                and result.get('node_content') is None)
    operator=result.get('operator')
    if (result.get('page')!=page or not operator or operator.get('scope')!='operator_profile'
            or result.get('run') is not None or result.get('node_content') is not None):return False
    if page=='operator_detail':return operator.get('complete') is True
    if page=='operator_module':
        return all(key in operator.get('fields',{}) for key in ('module_id','module_level'))
    return False
