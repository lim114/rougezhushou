"""Expose confirmed same-run relic history alongside offline estimates."""

def apply_relic_history_notice(scenario,result):
    """Expose unresolved retained stats without applying a lost relic again."""
    inventory=scenario.get('inventory_status',{})
    context=scenario.get('relic_history_context',{})
    if (inventory.get('source')!='run_capture' or not context.get('run_id')
            or context['run_id']!=inventory.get('run_id')):return
    records=[record for record in context.get('persistent_growth_unknowns',[])
        if record.get('id')=='rogue_6_start_4'
        and record.get('source')=='same_run_confirmed_relic_history'
        and record.get('growth_status')=='unknown']
    if not records:return
    from copy import deepcopy
    result['relic_history_context']=deepcopy(context)
    warning=('襁褓九头蛇：本局曾确认持有；已获得的我方加成在失去藏品后仍保留。'
        '累计成长尚未确认，预计攻击与生命未包含这部分未知加成；当前数值仅供已支持效果参考，不能视为加成为0。'
        ' 来源：https://prts.wiki/index.php?title=沉沦者的黑流树海/拟造物质编目&oldid=433329')
    for status in (result['estimate'],result['relic_resolution']):
        status['complete']=False
        if warning not in status['warnings']:status['warnings'].append(warning)
