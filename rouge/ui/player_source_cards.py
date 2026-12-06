"""Readable source cards; observations remain per-pool, never merged by node name."""
from rouge.ui.widgets.map_visuals import ICONS, node_sprite
from rouge.data_ref import public_archive

def source_cards(index,version,identity):
    from rouge.ui.player_item_sources import pool_label
    from rouge.ui.player_source_map import PAIRS
    pools=[];nodes=[]
    for pool in index.pools(version,identity)if index else[]:
        observations=public_archive.distributions(pool)
        summary=next((d for key,_,d in observations if key=='summary'),None)
        frequency='暂无可核对统计';counts=''
        if summary:
            row=public_archive.member_frequency(pool, summary, identity)
            if row and row['rate']is not None:frequency=f"历史候选频率 {row['rate']:.2%}";counts=f"来源汇总：{row['count']}／{row['total']}次候选出现"
        elif observations:frequency='有分组统计，展开查看'
        if pool['name'].startswith('失与得：')and pool['name'].endswith('输入'):
            frequency='可作为交换提供物，并非奖励池';counts='仅表示此集合允许交出，不表示能够从中获得。'
        record={'id':pool['id'],'title':pool_label(pool),'frequency':frequency,'counts':counts,'version':version}
        pools.append(record)
        bindings={b['nodeName']:b.get('nodeType')for b in pool.get('nodeBindings',[])if b.get('nodeName')}
        for name,node_type in bindings.items():
            nodes.append({**record,'title':name,'pool_name':pool['name'],'map_kind':name if PAIRS.get(node_type)==name else None})
    return {'pools':pools,'nodes':nodes}

from PySide6.QtCore import Signal,Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QScrollArea,QSizePolicy

class SourceCards(QScrollArea):
    poolChosen=Signal(str)
    nodeChosen=Signal(str,str)
    def __init__(self,parent=None,*,game=False):
        super().__init__(parent);self.setWidgetResizable(True);self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.host=QWidget();self.body=QVBoxLayout(self.host);self.body.setContentsMargins(0,0,6,0);self.setWidget(self.host);self.buttons=[]
        self.game = game
        self.setStyleSheet('QScrollArea,QScrollArea QWidget{background:transparent;} QPushButton{background:#20302e;border:1px solid #47635b;border-left:2px solid #9bd6c1;border-radius:11px;color:#d9eee4;padding:9px;text-align:left;} QPushButton:checked{background:#36534a;}')
        if game:
            self.setStyleSheet(self.styleSheet() + '''
                QFrame[sourcePanel="true"] {background:#232426;border:1px solid #414245;border-radius:12px;}
                QLabel[sourceHeading="true"] {font-weight:bold;color:#f6f4ef;padding:4px;}
                QPushButton {background:#323438;border:1px solid #505157;color:#f5f4f2;}
                QPushButton[sourcePill="true"] {background:#3b3c40;border-radius:19px;}
                QLabel[sourceFrequency="true"] {color:#aed8cb;}
                QPushButton:hover {background:#4a4c51;}
            ''')
    def install(self,groups):
        self.buttons=[]
        while self.body.count():
            item=self.body.takeAt(0)
            if item.widget():item.widget().deleteLater()
        sections=[('pools','藏品池',groups['pools']),('nodes','对应地图节点',[r for r in groups['nodes']if r.get('map_kind')]),('origins','其它取得来源',[r for r in groups['nodes']if not r.get('map_kind')])]
        if self.game:
            game_nodes = [row for row in groups['nodes'] if row['title'] in ICONS]
            sections = [sections[0], ('nodes', '可获取节点', game_nodes)]
        for key,title,rows in sections:
            if key=='origins'and not rows:continue
            column = self.body
            if self.game:
                panel = QFrame()
                panel.setProperty('sourcePanel', True)
                self.body.addWidget(panel)
                column = QVBoxLayout(panel)
                column.setAlignment(Qt.AlignmentFlag.AlignTop)
            label=QLabel(title);label.setTextFormat(Qt.TextFormat.PlainText);column.addWidget(label)
            label.setProperty('sourceHeading', self.game)
            host=QWidget();grid=QGridLayout(host);grid.setContentsMargins(0,0,0,0);grid.setSpacing(7);grid.setColumnStretch(0,1);grid.setColumnStretch(1,1);column.addWidget(host)
            for i,row in enumerate(rows):
                caption=row['title']+'\n'+(row.get('pool_name','')+'\n'if key!='pools'else'')+row['frequency']
                if self.game:
                    caption = row['title'] if key == 'pools' else row['title'] + '\n' + row['frequency']
                button=QPushButton();button.setAccessibleName(caption);button.setCheckable(True);button.setMinimumHeight(62);button.setMinimumWidth(0);button.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Minimum)
                if self.game:
                    button.setProperty('sourcePill', key == 'pools')
                    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    if key == 'pools':
                        button.setMinimumHeight(40)
                label=QLabel(caption,button);label.setTextFormat(Qt.TextFormat.PlainText);label.setWordWrap(True);label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
                box=QHBoxLayout(button);box.setContentsMargins(10,8,10,8)
                if key=='nodes':
                    picture=QLabel(button);size = 24 if self.game else 36;picture.setFixedSize(size,size);picture.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                    kind = row['title'] if self.game else row['map_kind']
                    picture.setPixmap(QPixmap.fromImage(node_sprite(kind)).scaled(size,size,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation));box.addWidget(picture);button.picture=picture
                if self.game and key == 'nodes':
                    label.setText(row['title'])
                    frequency = QLabel(row['frequency'], button)
                    frequency.setProperty('sourceFrequency', True)
                    frequency.setTextFormat(Qt.TextFormat.PlainText)
                    frequency.setWordWrap(True)
                    frequency.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                    frequency.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                    labels = QVBoxLayout()
                    labels.setSpacing(2)
                    labels.addWidget(label)
                    labels.addWidget(frequency)
                    box.addLayout(labels, 1)
                else:
                    box.addWidget(label,1)
                button.caption=label
                hint = row['counts'] or '未核对完整次数与分母；不是本局概率。'
                if self.game and key == 'nodes':
                    hint = row['pool_name'] + '\n' + hint
                if key == 'nodes' and row.get('map_kind'):
                    hint += '\n点击在助手地图查看这类节点；不表示本局可达或会掉落。'
                elif key == 'nodes':
                    hint += '\n点击查看所属池。'
                elif key == 'origins':
                    hint += '\n来源未直接对应地图节点；点击查看所属池条件。'
                button.setToolTip(hint)
                button.setProperty('poolIdentity',row['id']);button.setProperty('mapKind',row.get('map_kind'))
                if key=='nodes' and row.get('map_kind'):button.clicked.connect(lambda _,identity=row['id'],kind=row['map_kind']:self.nodeChosen.emit(identity,kind))
                else:button.clicked.connect(lambda _,identity=row['id']:self.poolChosen.emit(identity))
                grid.addWidget(button,i//2,i%2);self.buttons.append(button)
            if not rows:grid.addWidget(QLabel('暂无资料' if self.game else '该范围未列出；不表示没有取得途径。'),0,0,1,2)
        self.body.addStretch()
    def select(self,identity):
        for button in self.buttons:button.setChecked(button.property('poolIdentity')==identity)
