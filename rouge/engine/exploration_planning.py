"""Offline exploration references over explicit graph and inventory declarations.

These functions never read or mutate run state. Range membership, declared
resources and source-backed subtotals are separate from actual game eligibility.
"""
from rouge.engine.movement_rules import MOVEMENT_GAINS, ROUTE_RULES_SOURCE, _adjacency, _and, _graph, _integer, _item, _result, _type_candidates, _zone, itinerary, movement_effects, movement_options, movement_targets, reference_data
from copy import deepcopy
from collections import deque
from rouge.data_ref.base_settlement_planning import settlements


def item_catalog(kind=None):
    if kind is not None and kind not in ('MOVE','GOODS','PASSIVE'):
        raise ValueError('类型需要MOVE、GOODS、PASSIVE或留空。')
    return _result(items=[deepcopy(item) for item in reference_data()['items'].values()
                         if kind is None or item['kind']==kind])


def zone_catalog():
    """Keep all original zone IDs, including portals sharing one display name."""
    return _result(zones=[_zone(row) for row in reference_data()['zones'].values()])


def zone_budget(zone_id,action_points=None,walking_steps=None,item_id=None,goal_completed=None):
    """Payment subtotal and zone-specific exhaustion conditions, without ordering guesses."""
    if not isinstance(zone_id,str) or zone_id not in reference_data()['zones']:
        raise ValueError('区域需要固定原件中的唯一标识。')
    _integer(action_points,'行动力',optional=True);_integer(walking_steps,'徒步格点数',optional=True)
    if goal_completed is not None and type(goal_completed) is not bool:
        raise ValueError('目标完成状态需要布尔值或留空。')
    if walking_steps is not None and item_id is not None:
        raise ValueError('徒步与加工品分别是一种移动方案，不能同时填入。')
    item=_item(item_id,'MOVE') if item_id is not None else None
    cost=item['raw']['step'] if item else walking_steps
    grant=sum(row['amount'] for row in MOVEMENT_GAINS.get(item_id,[]) if row['resource']=='ap') if item else 0
    affordability=None if cost is None or action_points is None else action_points>=cost
    after_payment=action_points-cost if affordability is True else None
    after_grant=after_payment+grant if after_payment is not None else None
    zone=_zone(reference_data()['zones'][zone_id]);source_outcome=zone['source_stated_exhaustion_outcome']
    outcomes=[]
    if source_outcome=='pursuit':
        outcomes=[{'outcome':'pursuit','condition':'行动力耗尽且区域目标未完成',
                   'goal_condition_matches':None if goal_completed is None else not goal_completed},
                  {'outcome':'goal_resolved','condition':'区域目标完成；离层/结局实际流程另外核验',
                   'goal_condition_matches':goal_completed}]
    elif source_outcome=='return_original_zone':
        outcomes=[{'outcome':'return_original_zone','condition':'特殊区域行动力耗尽',
                   'goal_condition_matches':True,'return_zone_id':None}]
    boundary=after_payment==0 if after_payment is not None else None
    return _result(zone=zone,action_points_declared=action_points,walking_steps_declared=walking_steps,
                   movement_item=deepcopy(item),base_ap_cost=cost,source_stated_movement_ap_grant=grant,
                   base_cost_affordable=affordability,nominal_ap_after_payment=after_payment,
                   nominal_ap_after_stated_grant=after_grant,goal_completed_declared=goal_completed,
                   payment_zero_boundary=boundary,conditional_outcomes=outcomes,
                   actual_exhaustion_trigger=None,actual_final_ap=None,
                   limits=deepcopy(reference_data()['limits'])+[
                       '徒步格点数是声明成本；完成标志、住民、迷雾及其他来源费用未自动取得。',
                       '付款、移动奖励、羽瞰点返还及出口处理的执行顺序未核验；到零后再返还不能据此保证免追猎。',
                       '首领节点抵达不等于击败；特殊区返回原区域不冒充进入下一主层。'])


GOODS_EVENTS=('battle_completed','node_revealed','operator_recruited','movement_completed',
              'parts_obtained','item_obtained')
GOODS_DELTAS={
    ('rogue_6_scrap_G_02','battle_completed'):2,
    ('rogue_6_scrap_G_03','node_revealed'):1,
    ('rogue_6_scrap_G_04','operator_recruited'):3,
    ('rogue_6_scrap_G_07','parts_obtained'):1,
    ('rogue_6_scrap_G_09','parts_obtained'):4,
    ('rogue_6_scrap_G_10','movement_completed'):-2,
}


def goods_valuation(item_id,events=None,initial_estimate=None):
    """Source-backed estimate deltas over a declared event ledger; never a sale quote."""
    item=_item(item_id,'GOODS');_integer(initial_estimate,'初始估价',optional=True)
    if events is None:events=[]
    if not isinstance(events,list) or len(events)>1000: raise ValueError('估价事件需要至多1000项对象列表。')
    initial=item['raw']['sellPrice'] if initial_estimate is None else initial_estimate
    known_delta=0;unknown=[];rows=[];destroyed=False;destroyed_unknown=False;grants=[]
    for ordinal,event in enumerate(events,1):
        if not isinstance(event,dict) or event.get('kind') not in GOODS_EVENTS:
            raise ValueError('估价事件类别不在支持目录中。')
        count=event.get('count',1);_integer(count,'独立触发次数')
        perfect=event.get('perfect')
        if perfect is not None and type(perfect) is not bool: raise ValueError('完美作战需要布尔值或留空。')
        kind=event['kind'];delta=0;reasons=[];effects=[];status='no_source_stated_effect'
        if destroyed:
            status='after_declared_destruction'
        elif count:
            if (item_id,kind) in GOODS_DELTAS:
                delta=GOODS_DELTAS[(item_id,kind)]*count;status='known_description_delta'
            if item_id=='rogue_6_scrap_G_05' and kind=='movement_completed':
                reasons.append('每次移动后的随机估价变化缺范围和数值原件');status='random_change_unknown'
            if item_id=='rogue_6_scrap_G_06' and kind=='battle_completed':
                if perfect is True:
                    delta=4*count;status='known_description_delta'
                elif perfect is False:
                    destroyed=True;status='source_stated_destruction'
                else:
                    destroyed_unknown=True;reasons.append('作战完美状态未知：+4或损坏两个分支均保留')
                    effects=[{'condition':'perfect','estimate_delta':4*count},
                             {'condition':'nonperfect','destroyed':True}];status='condition_unknown'
            if item_id=='rogue_6_scrap_G_07' and kind=='item_obtained':
                grant={'item_id':'rogue_6_scrap_G_08','name':reference_data()['items']['rogue_6_scrap_G_08']['name'],
                       'quantity':3*count,'condition':'声明获得多生苔藓','source_selector':item['source_selector']}
                grants.append(grant);effects.append(deepcopy(grant));status='named_grant_reference'
                reasons.append('自身获得及派生3零件是否触发估价链的顺序/计数未核验；不自动追加parts_obtained')
        if destroyed_unknown and not destroyed:
            reasons.append('前序可能损坏，后续触发是否仍有效未知')
        known_delta+=delta
        for reason in reasons:unknown.append({'event_ordinal':ordinal,'reason':reason})
        rows.append({'event_ordinal':ordinal,'kind':kind,'count_declared':count,'perfect_declared':perfect,
                     'known_description_delta':delta,'status':status,'conditional_effects':effects,
                     'subtotal_before_unknown_effects':initial+known_delta,'source_selector':item['source_selector']})
    arithmetic=initial+known_delta
    return _result(item=deepcopy(item),initial_estimate_reference=initial,
                   initial_estimate_basis='fixed_sellPrice_parameter' if initial_estimate is None else 'caller_declaration',
                   events=rows,known_description_delta=known_delta,arithmetic_subtotal=arithmetic,
                   nominal_estimate=None if unknown or destroyed or destroyed_unknown else arithmetic,
                   destroyed_in_declared_ledger=destroyed,destruction_condition_unknown=destroyed_unknown,
                   unknown_effects=unknown,named_grant_references=grants,actual_sell_value=None,
                   valuation_floor_and_cap_verified=False,
                   limits=deepcopy(reference_data()['limits'])+[
                       'count表示声明的独立触发次数，不把一次批量获得自动拆成若干触发。',
                       '估价上下限、售卖修正、派生连锁与真实当前估价未自动取得；算术小计不是售价。',
                       '种子培育奖励、笼控器事件作用与随机价格范围没有完整池，保持原文参考。'])


def region_transition(transition,inventory=None,remaining_ap=None,exit_node_type=None,goal_success=None):
    """Conditional expiry and exit-resource dispositions, keeping portal exceptions."""
    if transition not in ('main_region_advance','portal_enter','portal_return'):
        raise ValueError('转移需要main_region_advance、portal_enter或portal_return。')
    _integer(remaining_ap,'剩余行动力',optional=True)
    if goal_success is not None and type(goal_success) is not bool:raise ValueError('目标成功需要布尔值或留空。')
    if transition=='main_region_advance' and exit_node_type not in ('FINAL','EVACUATE','BATTLE_BOSS'):
        raise ValueError('主区域转移需要明确险路尽头、险路小径或险路恶敌原类型。')
    if transition!='main_region_advance' and exit_node_type is not None:
        raise ValueError('秘境进出不是主区域出口，不填写主区域出口类型。')
    if inventory is None:inventory=[]
    if not isinstance(inventory,list) or len(inventory)>1000:raise ValueError('零件库存需要至多1000项对象列表。')
    rows=[];seen=set();conditional_losses=[];preserved=[]
    for ordinal,entry in enumerate(inventory,1):
        if not isinstance(entry,dict):raise ValueError('库存条目需要对象。')
        item=_item(entry.get('item_id'));instance=entry.get('instance_id',f'inventory:{ordinal}')
        if not isinstance(instance,str) or not instance or instance in seen:raise ValueError('库存实例标识需要唯一非空文字。')
        seen.add(instance);remaining=entry.get('remaining_uses');_integer(remaining,'剩余使用次数',optional=True)
        if remaining is not None and item['kind']!='MOVE':raise ValueError('remaining_uses只用于加工品；概念体另有激活次数。')
        if remaining is not None and remaining>item['raw']['count']:
            raise ValueError('剩余次数超过原件初始次数；额外来源尚未核验。')
        temporary='无法被携带至下一区域' in item['usage']
        expires=temporary and transition=='main_region_advance'
        portal_preserved=temporary and transition in ('portal_enter','portal_return')
        row={'instance_id':instance,'item_id':item['id'],'name':item['name'],'kind':item['kind'],
             'remaining_uses_declared':remaining,'source_stated_main_region_expiry':temporary,
             'expires_if_transition_succeeds':expires,'preserved_by_portal_exception':portal_preserved,
             'transition_success_declared':goal_success,'already_depleted_declared':remaining==0,
             'actual_retained':None,'source_selector':item['source_selector']}
        rows.append(row)
        if expires:conditional_losses.append(instance)
        elif portal_preserved:preserved.append(instance)
    resources={'source_rule_ap_conversion':None,'source_rule_carried_ap':None,'hope_conversion_ratio':None,
               'hope_gain':None,'next_region_total_ap':None,'named_item_grants':[]}
    if transition=='main_region_advance':
        if exit_node_type in ('FINAL','BATTLE_BOSS'):resources['source_rule_ap_conversion']=remaining_ap
        if exit_node_type=='FINAL':
            from rouge.data_ref.event_planning import final_ap_conversion
            reference=final_ap_conversion(remaining_ap)
            resources['hope_conversion_ratio']=reference['conversion_ratio_reference']
            resources['hope_gain_reference']=reference['hope_gain_reference']
            resources['conversion_original_choice_records']=reference['original_choice_records']
        elif exit_node_type=='EVACUATE':resources['source_rule_carried_ap']=remaining_ap
        if exit_node_type in ('FINAL','EVACUATE'):
            resources['named_item_grants']=[{'kind':'MOVE','quantity':1,'actual_pool_known':False,
                                            'rarity_constraint_known':False,'actual_granted':None}]
    return _result(transition=transition,exit_node_type=exit_node_type,goal_success_declared=goal_success,
                   remaining_ap_declared=remaining_ap,inventory_conditions=rows,
                   losses_if_transition_succeeds=conditional_losses,preserved_by_explicit_portal_exception=preserved,
                   resources=resources,route_rule_source=deepcopy(ROUTE_RULES_SOURCE),
                   actual_transition_completed=None,actual_inventory_after=None,
                   limits=deepcopy(reference_data()['limits'])+[
                       '只有重弹簧和小八界的跨主区域损坏被描述明确列出；其他零件没有新增过期规则。',
                       '秘境进出不损坏这两种暂存加工品，包括秘境获得的；不把秘境当下一主区域。',
                       '险路尽头的原choices明确等量希望，只在FINAL列1:1参考；首领出口比率与新区域总AP不借用此规则。'])


RESIDENT_NAMED_EXCLUSIONS=('BATTLE_SHOP','SCRAP_SHOP','EVACUATE','FINAL','DOOR',
                           'STORY','STORY_HIDDEN','BATTLE_SAVAGE')


def _resident_destination(node):
    types,basis=_type_candidates(node)
    if node.get('repeatable_declared') is True:return False,'declared_repeatable_node'
    if types and all(key in RESIDENT_NAMED_EXCLUSIONS for key in types):return False,'source_named_node_exclusion'
    if types and all(key=='EMPTY' for key in types) and node.get('completed_declared') is True:
        return False,'player_completed_clearing_exclusion'
    if not types:return None,'original_node_type_unknown'
    return None,'no_named_exclusion; full_destination_eligibility_unknown'


def resident_candidates(graph,post_node=None,residents=None,moves=1,floor=None,difficulty=None,
                        recall_mode=None,player_positions=None):
    """Initial connected-distance pool and independent bounded movement candidates."""
    nodes,start=_graph(graph);adjacency=_adjacency(graph,nodes)
    _integer(moves,'玩家移动次数',minimum=1)
    if moves>10:raise ValueError('居民候选展开最多10次移动。')
    if floor is not None and (type(floor) is not int or floor not in range(1,7)):
        raise ValueError('主层需要1–6的整数或留空。')
    _integer(difficulty,'保密等级',optional=True)
    if recall_mode is not None and type(recall_mode) is not bool:raise ValueError('追忆模式需要布尔值或留空。')
    gate=_and(None if floor is None else floor not in (1,6),None if difficulty is None else difficulty>=4)
    spawn=[];excluded=[]
    if post_node is not None:
        if not isinstance(post_node,str) or post_node not in nodes:raise ValueError('据点需要地图中的明确节点。')
        post_types,_=_type_candidates(nodes[post_node])
        if post_types and 'BATTLE_SAVAGE' not in post_types:raise ValueError('声明据点的明确原类型不是居民据点。')
        distances={post_node:0};queue=deque([post_node])
        while queue:
            current=queue.popleft()
            if distances[current]>=5:continue
            for other in adjacency[current]:
                if other not in distances:distances[other]=distances[current]+1;queue.append(other)
        for key,node in nodes.items():
            types,basis=_type_candidates(node);empty=None if not types else all(t=='EMPTY' for t in types)
            row={'node_id':key,'connected_distance':distances.get(key),
                 'initial_clearing_type_matches':empty,'type_basis':basis,'actual_spawn':None,
                 'probability':None,'known_post_gate_matches':gate}
            if key not in distances or empty is False or gate is False:
                row['exclusion_reasons']=[label for condition,label in ((key not in distances,'beyond_five_connected_steps'),
                    (empty is False,'not_original_clearing'),(gate is False,'source_post_gate_mismatch')) if condition]
                excluded.append(row)
            else:spawn.append(row)
    if residents is None:residents=[]
    if not isinstance(residents,list) or len(residents)>100:raise ValueError('居民位置需要至多100项对象列表。')
    if player_positions is not None:
        if (not isinstance(player_positions,list) or len(player_positions)>moves or
            any(not isinstance(key,str) or key not in nodes for key in player_positions)):
            raise ValueError('玩家移动后位置需要地图节点列表，长度不能超过移动次数。')
    movements=[];seen=set();occupied={step:set() for step in range(1,moves+1)}
    for ordinal,resident in enumerate(residents,1):
        if not isinstance(resident,dict) or not isinstance(resident.get('node_id'),str) or resident['node_id'] not in nodes:
            raise ValueError('居民需要地图中的位置。')
        identity=resident.get('id',f'resident:{ordinal}')
        if not isinstance(identity,str) or not identity or identity in seen:raise ValueError('居民标识需要唯一非空文字。')
        seen.add(identity);positions={resident['node_id']};steps=[]
        for step in range(1,moves+1):
            candidates={};rejects=[];fallbacks=[]
            for current in sorted(positions):
                found=False
                for other in sorted(adjacency[current]):
                    status,basis=_resident_destination(nodes[other])
                    row={'from':current,'to':other,'destination_condition_matches':status,'basis':basis,
                         'actual_selected':None,'probability':None}
                    if status is False:rejects.append(row)
                    else:candidates.setdefault(other,[]).append(row);found=True
                if not found:fallbacks.append({'from':current,'possible_position':current,
                                             'condition':'无未排除相邻节点；停留/其他回退规则未知'})
            positions=set(candidates);occupied[step].update(positions)
            steps.append({'movement_step':step,'candidate_positions':sorted(positions),
                          'navigation_candidates':[row for values in candidates.values() for row in values],
                          'source_excluded_transitions':rejects,'unresolved_fallbacks':fallbacks,
                          'actual_position':None})
        movements.append({'resident_id':identity,'initial_position_declared':resident['node_id'],'steps':steps})
    risk=[]
    for step,positions in occupied.items():
        player=player_positions[step-1] if player_positions is not None and step<=len(player_positions) else None
        risk.append({'movement_step':step,'possible_occupied_union':sorted(positions),
                     'player_position_declared':player,'source_candidate_overlap':None if player is None else player in positions,
                     'actual_collision_or_blockage':None})
    maximum=min(3,len(spawn)) if post_node is not None else None
    return _result(post_node=post_node,spawn_candidates=spawn,excluded_spawn_candidates=excluded,
                   source_maximum_residents=3,initial_count_upper_bound=maximum,
                   recalled_count_source_candidates=None if recall_mode is False else list(range((maximum if maximum is not None else 3)+1)),
                   actual_initial_count=None,known_post_gate_matches=gate,movement_candidates=movements,
                   player_route_risk=risk,resident_count_declaration_conflicts_source_max=len(residents)>3,
                   joint_collision_resolution_verified=False,route_rule_source=deepcopy(ROUTE_RULES_SOURCE),
                   limits=deepcopy(reference_data()['limits'])+[
                       '初始仅沿已声明连线计算距居民据点5步以内空地；类型未知仍保留，不用直线距离代替。',
                       '每次移动后相邻一格候选逐步展开；居民之间的碰撞、同步顺序、回退和实际选择未知。',
                       '临时占領不改变概念体原节点归属；候选并集不证明全部位置可以同时被占领。'])


COMMANDS={'items':item_catalog,'targets':movement_targets,'effects':movement_effects,
          'zones':zone_catalog,'budget':zone_budget,'valuation':goods_valuation,'options':movement_options,
          'itinerary':itinerary,'transition':region_transition,'residents':resident_candidates}
COMMANDS['settlements']=settlements

from rouge.engine.route_comparison import compare_routes
COMMANDS["compare-routes"]=compare_routes

from rouge.engine.route_search import search_routes
COMMANDS["search-routes"]=search_routes
