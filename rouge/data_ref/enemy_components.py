


def component_numbers(forecast):
    values=(forecast or{}).get('environment_component')or{}
    return ['未知'if values.get(key)is None else format(values[key],',.2f').rstrip('0').rstrip('.')
            for key in('maxHp','atk','def','magicResistance')]
