
from rouge.data_ref.catalog import catalog
from functools import lru_cache
from rouge.data_ref.catalog import tactical_tools

@lru_cache(maxsize=1)
def difficulty_families():
    """Index the pinned groups once; grade changes never require icon matching."""
    from rouge.data_ref.run_settings import config_data
    return {tier['relicId']:(key,tuple(group['relicData']))
            for key,group in config_data()['difficulty_upgrade_relic_groups'].items()
            for tier in group['relicData']}


def resolve_difficulty_icons(icons,difficulty):
    """Use the pinned grade mapping only for one unambiguous artwork family."""
    result=[dict(icon) for icon in icons]
    from rouge.data_ref.run_settings import config_data,difficulty_value
    grade=difficulty_value(difficulty)
    if grade is None:return result
    groups=difficulty_families()
    for icon in result:
        candidates=set(icon.get('candidates',[]))
        families={groups[rid][0] for rid in candidates if rid in groups}
        if len(families)!=1 or any(rid not in groups for rid in candidates):continue
        key,tiers=groups[next(iter(candidates))]
        eligible=[v for v in tiers if v['equivalentGrade']<=grade]
        if not eligible:continue
        tier=max(eligible,key=lambda v:v['equivalentGrade']);chosen=tier['relicId']
        if chosen not in candidates:continue
        if icon.get('confirmed') and icon.get('source')!='held_icon_and_run_difficulty':
            # A complete owned description is direct evidence. Do not silently
            # replace it with a possibly misread grade.
            if icon.get('name_usage_confirmed'):
                icon.pop('difficulty_conflict',None)
                owned=next((v for v in tiers if v['relicId']==icon['id']),None)
                if owned:
                    icon.update(difficulty_group=key,difficulty_tier=owned['equivalentGrade'],
                        tier_label=config_data().get('difficulty_upgrade_relic_labels',{}).get(str(owned['equivalentGrade'])))
                if chosen!=icon['id']:
                    icon['difficulty_conflict']={'grade':grade,'expected_id':chosen,'owned_id':icon['id']}
            continue
        icon.pop('difficulty_conflict',None)
        icon.update(id=chosen,confirmed=True,source='held_icon_and_run_difficulty',
                    difficulty=grade,difficulty_group=key,difficulty_tier=tier['equivalentGrade'],
                    tier_label=config_data().get('difficulty_upgrade_relic_labels',{}).get(str(tier['equivalentGrade'])),
                    difficulty_source=(difficulty or {}).get('source'))
    return result


def resolve_owned_icons(icons,cards):
    """Corroborate artwork with exact owned names/usages only when assignment is unique."""
    result=[dict(icon) for icon in icons]
    known=set(catalog()['relics'])|set(tactical_tools())
    names={c['id'] for c in cards if c.get('confirmed') and c.get('source')=='held_name_and_usage'
           and c.get('id') in known and c.get('candidates')==[c['id']]}
    occupied={r['id'] for r in result if r.get('confirmed')}
    for icon in result:
        if icon.get('confirmed'):continue
        choices=(set(icon.get('candidates',[]))&names)-occupied
        if len(choices)!=1:continue
        choice=next(iter(choices))
        slots=[r for r in result if not r.get('confirmed') and choice in r.get('candidates',[])]
        if len(slots)!=1:continue
        for field in ('difficulty','difficulty_group','difficulty_tier','tier_label','difficulty_source','difficulty_conflict'):
            icon.pop(field,None)
        icon.update(id=choice,confirmed=True,source='held_icon_and_usage',name_usage_confirmed=True)
        occupied.add(choice)
    return result
