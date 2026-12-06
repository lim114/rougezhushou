"""Five-second game-client hover using asynchronous, read-only pixels."""
from copy import deepcopy
import time
from PySide6.QtCore import QObject,QTimer,Signal,QPoint
from rouge.ui.player_game_binding import clamp_window

class HoverGate:
    def __init__(self,delay=5.,tolerance=6):self.delay=delay;self.tolerance=tolerance;self.reset()
    def reset(self):self.key=None;self.anchor=None;self.started=None;self.fired=False
    def update(self,snapshot,now):
        if not snapshot or not snapshot['active']or not snapshot['cursor_on_game']:self.reset();return False
        key=(tuple(snapshot['key']),tuple(snapshot['physical_client']));point=tuple(snapshot['cursor'])
        moved=self.anchor is None or max(abs(a-b)for a,b in zip(point,self.anchor))>self.tolerance
        if key!=self.key or moved:self.key=key;self.anchor=point;self.started=now;self.fired=False
        if not self.fired and now-self.started>=self.delay:self.fired=True;return True
        return False

class GameHover(QObject):
    received=Signal(object)
    def __init__(self,companion,owner):
        super().__init__(companion);self.companion=companion;self.owner=owner;self.gate=HoverGate();self.enabled=True;self.busy=False;self.serial=0;self.card=None;self.last_request=None;self.last_report=None
        self.visible_item = None
        self.next_review = 0.
        self.received.connect(self.accept);self.timer=QTimer(self);self.timer.setInterval(125);self.timer.timeout.connect(self.tick);self.timer.start()
    def set_enabled(self,value):self.enabled=bool(value);self.invalidate()
    def invalidate(self):
        self.serial+=1;self.gate.reset();self.last_request=None;self.visible_item=None
        if self.card:self.card.dismiss()
    def tick(self):
        if self.owner.closing or not self.enabled or self.companion.hidden_windows is not None:self.invalidate();return
        binding=self.companion.game_binding;snapshot=binding.snapshot
        if not snapshot or not snapshot['active']:
            if self.gate.key is not None or self.last_request is not None:self.invalidate()
            return
        key=(tuple(snapshot['key']),tuple(snapshot['physical_client']))
        holding = self.card and self.card.isVisible() and self.card.underMouse() and self.gate.key == key
        old=self.gate.key;anchor=self.gate.anchor
        now = time.monotonic()
        ready = False if holding else self.gate.update(snapshot,now)
        if old is not None and (self.gate.key!=old or self.gate.anchor!=anchor):
            self.serial+=1;self.last_request=None;self.visible_item=None
            if self.card:self.card.dismiss()
        if self.busy:
            if ready:self.gate.fired=False
            return
        if self.visible_item is not None and self.card.isVisible() and now >= self.next_review:
            request = {**self.last_request, 'review_item': self.visible_item}
            self.busy = True
            self.owner.vision.inspect(request)
            return
        if not ready:return
        context=deepcopy(self.owner.run.recognition_context());request={k:deepcopy(snapshot[k])for k in('key','target','physical_client','cursor')}
        request.update(serial=self.serial,run_id=context.get('run_id'),difficulty=(context.get('config')or{}).get('difficulty'));self.last_request=request;self.busy=True
        self.owner.vision.inspect(request)
    def accept(self,result):
        self.busy=False;request=result['request'];item=result['item'];self.last_report={'reason':result.get('reason'),'elapsed_seconds':result.get('elapsed_seconds'),'item_found':item is not None,'accepted':False}
        captured_at = request.get('captured_at')
        fresh = type(captured_at) in (int, float) and 0 <= time.time() - captured_at <= 2
        if 'review_item' in request:
            if request['serial'] != self.serial or self.visible_item is None:
                return
            if item is None or not fresh or self.owner.run.recognition_context().get('run_id') != request['run_id']:
                if item is not None and not fresh:
                    self.last_report['reason'] = '复核画面已过期'
                self.invalidate()
                return
            self.last_request['captured_at'] = captured_at
            self.visible_item = item
            self.next_review = time.monotonic() + 1.
            self.last_report.update(accepted=True, reason='悬停位置仍可核对')
            return
        if self.owner.closing or not self.enabled or self.companion.hidden_windows is not None or item is None or item.get('confirmed')is not True or request['serial']!=self.serial:return
        if self.owner.run.recognition_context().get('run_id')!=request['run_id']:self.last_report['reason']='本局已改变';return
        if not fresh:self.last_report['reason']='复核画面已过期';return
        target=self.companion.game_binding.target()
        if target is None or (target.get('hwnd'),target.get('pid'))!=tuple(request['key']):return
        snapshot=self.companion.game_binding.api.read(request['target'])
        if not snapshot or not snapshot['active']or not snapshot['cursor_on_game']:return
        if tuple(snapshot['key'])!=tuple(request['key'])or tuple(snapshot['physical_client'])!=tuple(request['physical_client']):return
        if max(abs(a-b)for a,b in zip(snapshot['cursor'],request['cursor']))>self.gate.tolerance:return
        if item.get('shop_snapshot'):
            from rouge.storage.shop_memory import remember
            remember(self.owner.run,item['shop_snapshot'],request['run_id'],request['captured_at'])
        from rouge.data_ref.expansion_reference import packet
        public=packet();record=public['current']['details']['items'].get(item['id'])if public else None
        if not record:return
        from rouge.ui.player_item_hover import ItemHoverCard
        panel=self.owner.inventory_panel;panel.reload_sources()
        if self.card is None:
            self.card=ItemHoverCard(self.companion,game=True)
            self.card.setProperty('playerVisibility','ephemeral')
            self.card.poolRequested.connect(self.companion.open_archive_pool)
            self.card.left.connect(self.invalidate)
        row={'id':item['id'],'name':record['name'],'icon':record.get('iconId')}
        if not self.card.install(row,panel.version.currentData(),panel.source_index,panel.source_signature):return
        self.card.notice.setText('游戏藏品 · '+self.card.notice.text())
        rect=snapshot['logical_client'];physical=snapshot['physical_client'];point=QPoint(round(rect.left()+(snapshot['cursor'][0]-physical[0])*rect.width()/physical[2]),round(rect.top()+(snapshot['cursor'][1]-physical[1])*rect.height()/physical[3]))
        area=rect.intersected(snapshot['screen'].availableGeometry())
        if area.width()<self.card.minimumSizeHint().width()or area.height()<self.card.minimumSizeHint().height():
            self.last_report['reason']='游戏可见范围太小，未弹出超界卡片';return
        right = area.right() - point.x() - 1
        left = point.x() - area.left() - 1
        width = min(570, max(left, right))
        if width >= self.card.minimumSizeHint().width():
            self.card.resize(width,min(420,area.height()))
            x = point.x() + 2 if right >= width else point.x() - width - 1
            y = point.y() - 36
        else:
            self.card.resize(min(570,area.width()),min(420,area.height()))
            x = point.x() + 2
            y = point.y() + 2 if point.y() + self.card.height() <= area.bottom() else point.y() - self.card.height() - 1
        self.card.move(x,y)
        clamp_window(self.card,area)
        # Commit state before showing, since Qt can immediately deliver an enter event.
        self.last_request = request
        self.visible_item = item
        self.next_review = time.monotonic() + 1.
        self.card.show()
        self.last_report.update(accepted=True,reason='已显示鼠标下藏品资料')
    def close(self):self.timer.stop();self.enabled=False;self.invalidate()
