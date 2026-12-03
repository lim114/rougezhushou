


from rouge.core.numeric import _single
FIELDS = {'attack_pct': 'attack', 'hp_pct': 'hp', 'defense_pct': 'defense',
          'attack_speed': 'attack_speed', 'resistance_flat': 'resistance',
          'redeploy_delta': 'redeploy_seconds'}


def rune_operand(effect):
    if effect.get('native_count_scale') == 'float32_before_fp':
        return _single(effect['native_rune_base']) * _single(effect['native_rune_factor'])
    return effect['value']
