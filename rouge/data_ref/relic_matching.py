
from rouge.data_ref.knowledge_store import cached_table
from rouge.data_ref.knowledge_store import data_json

@cached_table
def mechanics():
    data=data_json('relic-mechanics')
    for entries in (data['relics'],data['char_buffs']):
        for identity,entry in entries.items():
            for binding in entry.get('bound_char_buffs',[]):
                target=binding['id']
                if target not in data['char_buffs'] or 'effects' not in data['char_buffs'][target]:
                    raise ValueError(f'关联强化资料缺失：{identity} → {target}。')
    return data


def matches(effect,profile,token=False):
    profession='token' if token else profile['profession']
    return (not effect.get('profession') or profession in effect['profession'].split('|')) and (
        not effect.get('position') or effect['position']==profile.get('position')) and (
        not effect.get('subprofession') or profile.get('subprofession_id') in effect['subprofession'].split('|'))
