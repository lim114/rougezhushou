"""Foldable, exact-reference mechanism overview; never substitutes base stats."""
from PySide6.QtCore import Qt,QSize,Signal,QModelIndex
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QTreeWidget,QTreeWidgetItem,QHeaderView,QSizePolicy,QAbstractItemView,QTreeView
from rouge.data_ref.current_enemy_traits import MOTION,ATTACK,DAMAGE
from rouge.ui.wrapped_item_delegate import WrappedItemDelegate


def overview_cells(enemy,forecast=None):
    traits=enemy.get('declared_traits')or{};values=traits.get('values')or{}
    kinds=[MOTION.get(values.get('motion'),'行动方式未核对'),ATTACK.get(values.get('applyWay'),'攻击途径未核对')]
    damage=traits.get('handbook_damage_types')
    if damage:kinds.append('图鉴：'+'、'.join(DAMAGE.get(v,'类型未核对')for v in damage))
    text='\n'.join(enemy['abilities'])or enemy['description']or'尚无独立说明，请查看完整资料。'
    from rouge.data_ref.enemy_components import component_numbers
    return [enemy['name'],*component_numbers(forecast),'\n'.join(kinds),text]


def configure_view(view):
    """Native Qt views use independent delegates over the same source model."""
    view.setIconSize(QSize(36,36));view.setWordWrap(True);view.setIndentation(15);view.setAllColumnsShowFocus(True)
    view.setItemDelegate(WrappedItemDelegate(view,(5,6)));view.setTextElideMode(Qt.TextElideMode.ElideNone);view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    header=view.header()
    for column,width in enumerate((150,80,75,70,70,125)):
        header.setSectionResizeMode(column,QHeaderView.ResizeMode.Interactive);view.setColumnWidth(column,width)
    header.setSectionResizeMode(6,QHeaderView.ResizeMode.Interactive);view.setColumnWidth(6,240);header.setMinimumSectionSize(65)
    header.sectionResized.connect(view.doItemsLayout)
    view.setStyleSheet('QHeaderView::section {background:#333333;color:#ededed;border:1px solid #585858;padding:5px;} QTreeView::item {padding:4px;border-bottom:1px solid #585858;border-right:1px solid #585858;}')


class EnemyOverview(QWidget):
    selected=Signal(str)

    def __init__(self,parent=None):
        super().__init__(parent);self._scope=None;self._expanded={}
        self.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Ignored)
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.notice=QLabel('按分类查看敌人，点选条目查看机制。');self.notice.setWordWrap(True);layout.addWidget(self.notice)
        self.tree=QTreeWidget();self.tree.setAccessibleName('按普通精英领袖分组的敌人机制总览');self.tree.setHeaderLabels(['敌人','生命分项','攻击分项','防御分项','法抗分项','行动与攻击（资料）','机制说明']);configure_view(self.tree)
        self.preview=QTreeView();self.preview.setAccessibleName('地图下方的敌人机制表；与敌人页共用准确资料');self.preview.setModel(self.tree.model());configure_view(self.preview)
        layout.addWidget(self.tree,1)
        self.tree.currentItemChanged.connect(lambda item,_:self._select(item))
        self.tree.itemClicked.connect(lambda item,_:self._select(item))
        self.tree.itemActivated.connect(lambda item,_:self._select(item))

    def _select(self,item):
        key=item.data(0,Qt.ItemDataRole.UserRole)if item is not None else None
        if key is not None:self.selected.emit(key)

    def set_rows(self,enemies,entries,scope,forecasts=None):
        same=self._scope==scope and scope is not None
        preview=self.preview;root=QModelIndex();preview_offset=preview.verticalScrollBar().value()if same else 0;preview_horizontal=preview.horizontalScrollBar().value()if same else 0
        preview_expanded={self.tree.topLevelItem(i).data(0,Qt.ItemDataRole.UserRole+1):preview.isExpanded(self.tree.model().index(i,0))for i in range(self.tree.topLevelItemCount())}if same else{}
        preview_key=preview.currentIndex().siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)if same else None
        if same:
            for i in range(self.tree.topLevelItemCount()):
                group=self.tree.topLevelItem(i);self._expanded[group.data(0,Qt.ItemDataRole.UserRole+1)]=group.isExpanded()
        else:self._expanded={}
        self._scope=scope;offset=self.tree.verticalScrollBar().value()if same else 0;horizontal=self.tree.horizontalScrollBar().value()if same else 0
        blocked=self.tree.blockSignals(True);self.tree.clear();lookup={e['key']:e for e in enemies};groups={};numeric_columns=set()
        for _,key,icon in entries:
            enemy=lookup[key];tier=enemy['tier'];label={'NORMAL':'普通','ELITE':'精英','BOSS':'领袖'}.get(tier,'类别未确认')
            if tier not in groups:
                group=QTreeWidgetItem([label]);group.setData(0,Qt.ItemDataRole.UserRole+1,tier);self.tree.addTopLevelItem(group);group.setFirstColumnSpanned(True);groups[tier]=group
            forecast=(forecasts or{}).get(key)
            values=(forecast or{}).get('environment_component')or{}
            numeric_columns.update(column for column,name in enumerate(('maxHp','atk','def','magicResistance'),1)if values.get(name)is not None)
            item=QTreeWidgetItem(overview_cells(enemy,forecast));item.setData(0,Qt.ItemDataRole.UserRole,key);item.setIcon(0,icon)
            for column in range(7):item.setTextAlignment(column,Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignTop)
            item.setToolTip(0,enemy['name']+' · 引用资料'+str(enemy['reference_index']+1)+'；同名不同引用分开保留')
            for column in range(1,5):item.setToolTip(column,'仅已证环境分项；完整本局总量未知。\n'+(forecast or{}).get('conditions_label','难度与区域尚未带入')+'\n'+'\n'.join((forecast or{}).get('player_pending',[])))
            item.setToolTip(5,'资料中的行动与攻击声明，不证明当前阻挡、免疫或阶段状态。');item.setToolTip(6,'\n'.join(enemy['abilities'])or enemy['description']);groups[tier].addChild(item)
            if preview_key==key:preview.setCurrentIndex(self.tree.indexFromItem(item))
        for tier,group in groups.items():
            group.setText(0,group.text(0)+' · '+str(group.childCount())+'条候选资料');group.setExpanded(self._expanded.get(tier,True))
            index=self.tree.indexFromItem(group);preview.setFirstColumnSpanned(index.row(),root,True);preview.setExpanded(index,preview_expanded.get(tier,True))
        for view in(self.tree,preview):
            for column in range(1,5):view.setColumnHidden(column,column not in numeric_columns)
        self.notice.setToolTip(('首页仅显示有已证数据的数值列；环境分项不含全部藏品、阶段和技能影响，完整本局总量仍未知，不用白值填入。'if numeric_columns else'完整生命、攻击、防御和法抗尚未核验，不用白值填入；首页先显示行动与机制。')+'点选敌人可查看条件和完整资料，候选条数不是实际敌人数。')
        self.notice.setText('数值：关卡与难度修正分项。点选敌人查看条件。'if numeric_columns else'按分类查看敌人，点选条目查看机制。完整面板：待补齐本局修正。')
        self.tree.doItemsLayout();self.tree.verticalScrollBar().setValue(offset);self.tree.horizontalScrollBar().setValue(horizontal);self.tree.blockSignals(blocked)
        preview.doItemsLayout();preview.verticalScrollBar().setValue(preview_offset);preview.horizontalScrollBar().setValue(preview_horizontal)
