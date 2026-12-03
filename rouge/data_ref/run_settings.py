
from rouge.core.constants import NORMAL_GRADES
from rouge.data_ref.knowledge_store import cached_table
from rouge.data_ref.knowledge_store import data_json
from copy import deepcopy

@cached_table
def config_data():
    return data_json('run-config')


def difficulty_value(record):
    if not isinstance(record,dict) or any(record.get(field,'NORMAL')!='NORMAL'
            for field in ('modeDifficulty','mode')):return None
    grade=record.get('value')
    return grade if type(grade) is int and grade in NORMAL_GRADES else None


def confirmed_config(run_context):
    """Only a caller's current-run snapshot may avoid a new badge search."""
    if not isinstance(run_context,dict) or not isinstance(run_context.get('run_id'),str) or not run_context['run_id']:return {}
    records=run_context.get('config',{});result={}
    if not isinstance(records,dict):return result
    difficulty=records.get('difficulty')
    if difficulty_value(difficulty) is not None and difficulty.get('captured_at') is not None:
        result['difficulty']=deepcopy(difficulty)
    squad=records.get('squad')
    if (isinstance(squad,dict) and squad.get('captured_at') is not None
            and isinstance(squad.get('id'),str)):
        known=config_data()['squads'].get(squad.get('id'))
        if known and known['name']==squad.get('name'):result['squad']=deepcopy(squad)
    for record in result.values():
        # The value survives a resize; geometry belongs to its original frame.
        record.pop('badge',None)
        record['reused_from_run']=run_context['run_id']
    return result
