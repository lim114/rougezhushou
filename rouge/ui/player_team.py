"""Read-only recruited roster; account facts and unresolved flags never fill gaps."""
from rouge.data_ref.catalog import operator_profiles,catalog
from rouge.data_ref.record_flags import active_record,projected_run_metadata
from rouge.ui.view_catalog import PROFESSIONS,portrait_icon,profession_icon,skill_icon

def qualified_fields(record, profile):
    invalid=record.get('invalid_fields',[])
    fields={k:v for k,v in record.get('fields',{}).items()if k not in invalid}
    phases=profile.get('phases',[])
    elite=fields.get('elite')
    if type(elite) is int and 0 <= elite < len(phases):
        cap = phases[elite]['max_level']
    else:
        fields.pop('elite', None)
        cap = max((phase['max_level'] for phase in phases), default=0)
    for key,low,high in [('level',1,cap),('potential',1,6),('selected_skill',1,len(profile.get('skills',[]))),('module_level',0,3)]:
        value=fields.get(key)
        if type(value)is not int or not low<=value<=high:fields.pop(key,None)
    trust=fields.get('trust')
    if type(trust)not in(int,float)or not 0<=trust<=100:fields.pop('trust',None)
    module_id = fields.get('module_id')
    if module_id is None:
        invalid_module = fields.get('module_level', 0) > 0
    else:
        invalid_module = all(module['id'] != module_id for module in profile.get('modules', []))
    if invalid_module:
        fields.pop('module_id', None)
        fields.pop('module_level', None)
    return fields

def crew_rows(state):
    profiles=operator_profiles();rows=[]
    for identity,raw in state.get('operators',{}).items():
        if raw.get('scope')=='account'or not active_record(raw,'present'):continue
        record=projected_run_metadata(raw);profile=profiles.get(identity,{})
        fields=qualified_fields(record,profile)
        rows.append({'id':identity,'name':profile.get('name')or record.get('name')or'姓名待核对','profession':profile.get('profession'),'profile':profile,'record':record,'fields':fields,'calculable':identity in catalog()['operators']})
    return rows

def crew_text(row):
    f=row['fields'];r=row['record'];p=row['profile']
    def value(key,suffix=''):
        return str(f[key]) + suffix if key in f else '未读到'
    labels=[row['name']+' · '+PROFESSIONS.get(row['profession'],'职业未确认'),'本局培养（只读）','精英阶段：'+value('elite'),'等级：'+value('level'),'潜能：'+value('potential'),'信赖加成进度：'+value('trust','%')]
    advanced=r.get('advanced');labels+=['本局进阶：'+('已进阶'if advanced is True else'未进阶'if advanced is False else'未确认')]
    from rouge.data_ref.relic_matching import mechanics
    from rouge.ui.run_metadata_view import format_run_buff_status
    labels+=['个人强化：'+format_run_buff_status({**r,'scope':'run'},mechanics()['char_buffs'])]
    labels+=['招募来源：'+{'emergency_hire':'应急雇佣（已读标记）','non_emergency':'非应急雇佣（已读标记）'}.get(r.get('recruitment_kind'),'未确认')]
    module=f.get('module_id');entry=next((m for m in p.get('modules',[])if m['id']==module),None)
    labels+=['模组：'+(entry['name']if entry else'未装备'if module is None and 'module_id'in f else'名称未核对'if module else'未读到')+'；阶段：'+value('module_level')]
    selected=f.get('selected_skill');labels+=['所选技能：'+((p['skills'][selected-1]['levels'][0].get('name')or'名称未核对')if selected is not None else'未读到'),'','已读技能等级']
    for i,skill in enumerate(p.get('skills',[]),1):
        rank=r.get('skill_ranks',{}).get(str(i));rank=None if str(i)in r.get('invalid_skill_ranks',[])else rank
        text=('专精'+{8:'一',9:'二',10:'三'}[rank]if rank in(8,9,10)else'等级'+str(rank)if 1<=rank<=7 else'未读到')if type(rank)is int else'未读到'
        name=(skill.get('levels')or[{}])[0].get('name')or f'第{i}技能';labels.append(name+'：'+text)
    labels+=['','信赖按属性加成进度显示，100%封顶；不把它冒充游戏信赖总进度。','未读信息不会用账号详情补齐；这是最近培养记录，不代表所有藏品加成已核对或本局实际面板。']
    return '\n'.join(labels)

from PySide6.QtCore import Qt,QSize,Signal,QSignalBlocker
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QTabWidget,QListWidget,QListWidgetItem,QPlainTextEdit,QPushButton,QLineEdit
class TeamPanel(QWidget):
    openOperator=Signal(str)
    def __init__(self,run,parent=None):
        super().__init__(parent);self.run=run;self.rows={};self.key=None;body=QVBoxLayout(self)
        self.notice=QLabel();self.notice.setWordWrap(True);body.addWidget(self.notice);self.tabs=QTabWidget();body.addWidget(self.tabs,1);self.lists={}
        for key,label in[(None,'总览（已招募）'),*PROFESSIONS.items(),('unknown','职业待确认')]:
            widget=QListWidget();widget.setIconSize(QSize(48,48));self.tabs.addTab(widget,profession_icon(key)if key in PROFESSIONS else portrait_icon('operator',''),label);self.lists[key]=widget;widget.currentItemChanged.connect(self.selected)
        self.tabs.currentChanged.connect(self.selected);self.detail=QPlainTextEdit();self.detail.setReadOnly(True);body.addWidget(self.detail,1);self.skills=QListWidget();self.skills.setIconSize(QSize(30,30));self.skills.setMaximumHeight(125);body.addWidget(self.skills);self.calculate=QPushButton('查看这名干员的本局计算');self.calculate.clicked.connect(self.open_selected);body.addWidget(self.calculate);self.refresh()
    def refresh(self):
        rows=crew_rows(self.run.state);key=repr(rows)
        if key==self.key:return
        self.key=key;old={k:item.data(Qt.ItemDataRole.UserRole)if (item:=w.currentItem())else None for k,w in self.lists.items()};positions={k:w.verticalScrollBar().value()for k,w in self.lists.items()};self.rows={r['id']:r for r in rows}
        for k,w in self.lists.items():
            w.blockSignals(True);w.clear()
            for row in rows:
                if k is not None and(k=='unknown'and row['profession']in PROFESSIONS or k!='unknown'and row['profession']!=k):continue
                picture=portrait_icon('operator',row['id']);item=QListWidgetItem(picture,row['name']+' · '+PROFESSIONS.get(row['profession'],'职业未确认')+(' · 图片待补'if picture.isNull()else''));item.setData(Qt.ItemDataRole.UserRole,row['id']);w.addItem(item)
                if row['id']==old[k]:w.setCurrentItem(item)
            w.verticalScrollBar().setValue(positions[k]);w.blockSignals(False)
        count=self.run.state.get('crew_count');self.notice.setText(f'已确认在队{len(rows)}名。'+(f'已读队伍总数{count}名；缺少的成员仍待读取。'if type(count)is int and count>len(rows)else'名单是否完整仍需队伍页面证据。')+'仅本局记录，未知和已离队不混入总览；头像和职业来自固定资料。')
        self.selected()
    def selected(self,*_):
        item=self.tabs.currentWidget().currentItem();row=self.rows.get(item.data(Qt.ItemDataRole.UserRole))if item else None
        text=crew_text(row)if row else'选择已招募干员查看本局培养；不展示白值或代填未读信息。'
        if self.detail.toPlainText()!=text:
            self.detail.setPlainText(text);self.skills.clear()
            for index,skill in enumerate(row['profile'].get('skills',[])if row else[],1):
                name=skill['levels'][0]['name'];self.skills.addItem(QListWidgetItem(skill_icon(skill['id']),name+(' · 当前所选'if row['fields'].get('selected_skill')==index else'')))
        self.calculate.setVisible(bool(row and row['calculable']))
    def open_selected(self):
        item=self.tabs.currentWidget().currentItem();row=self.rows.get(item.data(Qt.ItemDataRole.UserRole))if item else None
        if row and row['calculable']:self.openOperator.emit(row['id'])


class AllOperatorsPanel(QWidget):
    """Directory names, in-run observations and account references stay distinct."""

    openOperator = Signal(str)

    def __init__(self, run, account):
        super().__init__()
        self.run = run
        self.account = account
        self.profiles = operator_profiles()
        self.total = len(self.profiles)
        self.rows = {}
        self.signature = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('固定干员目录 · 分开显示本局已读与本机账号缓存'))
        self.search = QLineEdit()
        self.search.setPlaceholderText('搜索干员名称')
        layout.addWidget(self.search)
        self.entries = QListWidget()
        self.entries.setIconSize(QSize(36, 36))
        layout.addWidget(self.entries, 2)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        layout.addWidget(self.detail, 1)
        self.calculate = QPushButton('前往伤害计算')
        layout.addWidget(self.calculate)
        self.search.textChanged.connect(self.refresh)
        self.entries.currentItemChanged.connect(self.selected)
        self.calculate.clicked.connect(self.open_selected)
        self.selected()

    def refresh(self, *_):
        query = self.search.text().strip().casefold()
        current = self.entries.currentItem()
        preferred = current.data(Qt.ItemDataRole.UserRole) if current else None
        crew = {row['id']: row for row in crew_rows(self.run.state)}
        profiles = self.profiles | {key: row['profile'] for key, row in crew.items() if key not in self.profiles}
        self.total = len(profiles)
        rows = {}
        for identity, profile in profiles.items():
            reading = crew.get(identity)
            name = profile.get('name') or reading['name']
            if query not in name.casefold():
                continue
            account = self.account.view(identity) if identity in self.account.records else {}
            rows[identity] = (name, reading, account)
        signature = (self.run.state['id'], rows)
        if signature == self.signature:
            return
        self.signature = signature
        self.rows = rows
        offset = self.entries.verticalScrollBar().value()
        with QSignalBlocker(self.entries):
            self.entries.clear()
            for identity, (name, reading, account) in rows.items():
                source = '本局已读' if reading else '本局未读'
                if account:
                    source += ' · 账号缓存'
                item = QListWidgetItem(portrait_icon('operator',identity), f'{name} · {source}')
                item.setData(Qt.ItemDataRole.UserRole, identity)
                self.entries.addItem(item)
                if identity == preferred:
                    self.entries.setCurrentItem(item)
            self.entries.verticalScrollBar().setValue(offset)
        self.selected()

    def selected(self, *_):
        current = self.entries.currentItem()
        identity = current.data(Qt.ItemDataRole.UserRole) if current else None
        if identity is None:
            self.detail.setPlainText('选择干员查看已读培养和账号参考。')
        else:
            name, reading, account = self.rows[identity]
            text = crew_text(reading) if reading else f'{name}\n本局培养与招募状态：未读'
            if account:
                fields = account.get('fields', {})
                training = ' · '.join(f'{label} {fields[key]}' for key, label in
                                    (('elite','精英'),('level','等级'),('potential','潜能'),('trust','信赖进度'))
                                    if key in fields)
                text += '\n\n本机账号缓存（模拟参考）\n' + (training or '培养字段未读')
            if self.detail.toPlainText() != text:
                self.detail.setPlainText(text)
        self.calculate.setEnabled(identity in self.profiles)

    def open_selected(self):
        item = self.entries.currentItem()
        if item is not None and self.calculate.isEnabled():
            self.openOperator.emit(item.data(Qt.ItemDataRole.UserRole))
