
from rouge.data_ref.record_flags import record_flag
import sys

def nonnegative_integer(value):
    return type(value) is int and 0 <= value <= sys.float_info.max


def complete_inventory(state):
    from rouge.data_ref.catalog import catalog, tactical_tools
    if state.get('inventory_verified') is not True or not nonnegative_integer(state.get('relic_count')):
        return False
    collections = [('relics', catalog()['relics']), ('tactical_tools', tactical_tools())]
    total = 0
    for field, known in collections:
        records = state.get(field, {})
        if not isinstance(records, dict):
            return False
        for identity, record in records.items():
            if not isinstance(record, dict):
                return False
            held = record_flag(record, 'held')
            if held is None:
                return False
            if held:
                if identity not in known:
                    return False
                total += 1
    from rouge.data_ref.relic_quantities import kettle_copies
    copies=kettle_copies(state)
    if copies is not None:total+=copies-1
    return total == state['relic_count']


def unique_archives(records):
    result = {}
    for record in records:
        identity = record['state']['id']
        # The store returns newest first. Never count two versions of one run twice.
        result.setdefault(identity, record)
    return list(result.values())
