


def recharge_requirement(scenario,cost):
    return max(0,cost-sum(r['value'] for r in scenario.get('_relic_rules',[]) if r['kind'] in ('end_sp','caster_end_sp')))
