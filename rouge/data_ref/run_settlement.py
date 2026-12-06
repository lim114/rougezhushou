"""Fields the player may transcribe from a settlement screen."""

import re

from rouge.data_ref.catalog import catalog


MANUAL_SOURCE = 'manual_note'
MANUAL_LABEL = '手动记录'
SETTLEMENT_MEASURES = {'score': '结算分', 'real_domain': '实托邦'}
SETTLEMENT_FIELDS = ('outcome', *SETTLEMENT_MEASURES, 'seed')
# The Qt numeric editor uses signed 32-bit integers.
MAX_SETTLEMENT_NUMBER = 2_147_483_647
# The portable field accepts a public token and excludes path and account syntax.
PUBLIC_SEED_TOKEN = re.compile('[A-Za-z0-9_-]{1,128}')


def outcomes():
    return {
        **{row['id']: row['name'] for row in catalog()['endings']},
        'failed': '探索失败',
        'abandoned': '主动结束',
    }


def validate_settlement(value):
    if type(value) is not dict or not value.keys() <= set(SETTLEMENT_FIELDS):
        raise ValueError('补录字段无法核对。')
    outcome = value.get('outcome')
    if outcome is not None and (type(outcome) is not str or outcome not in outcomes()):
        raise ValueError('请选择列表中的结局。')
    for key, name in SETTLEMENT_MEASURES.items():
        amount = value.get(key)
        if amount is not None and (type(amount) is not int or not 0 <= amount <= MAX_SETTLEMENT_NUMBER):
            raise ValueError(f'{name}需为非负整数，未读可留空。')
    seed = value.get('seed')
    if seed is not None and (type(seed) is not str or PUBLIC_SEED_TOKEN.fullmatch(seed) is None):
        raise ValueError('分享用种子请填写 1 至 128 个字母、数字、短横线或下划线。')
    return {key: value[key] for key in SETTLEMENT_FIELDS if value.get(key) is not None}
