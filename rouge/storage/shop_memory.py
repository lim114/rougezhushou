
from rouge.data_ref.shop_names import canonical
import sys
import time

def qualified(snapshot,*,items=None):
    from rouge.data_ref.expansion_reference import packet
    if not isinstance(snapshot,dict)or snapshot.get('source')!='fresh_shop_exact_names'or snapshot.get('complete')is not False:return None
    if items is None:
        public=packet()
        if public is None:return None
        items=public['current']['details']['items']
    rows=snapshot.get('items')
    if not isinstance(rows,list)or not rows:return None
    result=[];seen=set()
    for row in rows:
        if not isinstance(row,dict):return None
        identity=row.get('id');name=row.get('name')
        if not isinstance(identity,str)or not isinstance(name,str):return None
        item=items.get(identity)
        if not item or canonical(item['name'])!=canonical(name)or identity in seen:return None
        seen.add(identity);record={'id':identity,'name':item['name']}
        price=row.get('price')
        if type(price)is int and price>=0:record['price']=price
        result.append(record)
    return result


def remember(run,snapshot,expected_run,at):
    if run.state.get('id')!=expected_run or type(at)not in(int,float)or not -sys.float_info.max<=at<=sys.float_info.max or not 0<=time.time()-at<=2:return False
    return record_shop(run.state,snapshot,at)and run.save()


def record_shop(state,snapshot,at):
    """Shared validated observation entry; callers own freshness and persistence."""
    rows=qualified(snapshot)
    if rows is None:return False
    previous=next((r for r in reversed(state.get('history',[]))if r.get('kind')=='shop_items_read'),None)
    if previous and previous.get('items')==rows:return False
    state['history'].append({'kind':'shop_items_read','at':at,'source':'fresh_shop_exact_names','items':rows,'complete':False});return True


def recorded_shops(state):
    """Keep observation order; timestamps and the absence of an item prove no sale."""
    candidates=[]
    for position,row in enumerate(state.get('history',[])):
        if not isinstance(row,dict)or row.get('kind')!='shop_items_read':continue
        at=row.get('at')
        if type(at)not in(int,float)or not 0<=at<=sys.float_info.max:continue
        candidates.append((position,row))
    if not candidates:return []
    from rouge.data_ref.expansion_reference import packet
    public=packet()
    if public is None:return []
    result=[]
    for position,row in candidates:
        items=qualified(row,items=public['current']['details']['items'])
        if items is not None:result.append((position,{**row,'items':items}))
    return result


def compare_shops(rows,selected):
    index=next((i for i,(key,_)in enumerate(rows)if key==selected),None)
    if index is None:return None
    current=rows[index][1]['items']
    if index==0:return {'previous':None,'first':current,'added':[],'unread':[],'both':[]}
    previous=rows[index-1][1]['items'];old={r['id']for r in previous};now={r['id']for r in current}
    result={'previous':rows[index-1][0],'first':[],
        'added':[r for r in current if r['id']not in old],
        'unread':[r for r in previous if r['id']not in now],
        'both':[r for r in current if r['id']in old]}
    prices={r['id']:r['price']for r in previous if 'price'in r}
    changes=[{'name':r['name'],'previous':prices[r['id']],'current':r['price']}
        for r in current if 'price'in r and r['id']in prices and r['price']!=prices[r['id']]]
    if changes:result['price_changes']=changes
    return result


def comparison_text(comparison):
    if comparison is None:return '尚无可比较的商店读取记录。'
    if comparison['previous']is None:return '这是本局第一份可用商店清单，尚无前次记录可对照。'
    lines=['与前一份已读清单对照']
    for key,label in(('added','本次新读到'),('unread','前次读到、本次未读到'),('both','两次都读到')):
        lines.append(label+'：'+('、'.join(r['name']for r in comparison[key])or'无'))
    for row in comparison.get('price_changes',[]):lines.append(f"已读标价变化：{row['name']} {row['previous']}→{row['current']}源石锭")
    return '\n'.join(lines)+'\n\n对照范围：两次读取记录中的商品与标价。'
