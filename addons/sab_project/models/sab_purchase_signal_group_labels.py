"""Display exact immutable quantities from a server-generated group key."""
import json
from fractions import Fraction


def group_quantity_labels(key, unit):
    payload = json.loads(key)
    if not isinstance(payload, list) or len(payload) != 10 or payload[0] != 'sab-purchase-signal-group-v1':
        raise ValueError('Ungültiger Gruppenfreigabeschlüssel')

    def label(ratio):
        if (not isinstance(ratio, list) or len(ratio) != 2
                or any(type(value) is not int or value <= 0 for value in ratio)):
            raise ValueError('Ungültige Gruppenmenge')
        return f'{Fraction(*ratio)} {unit}'

    return {'quantity_label': label(payload[8]),
            'maximum_label': label(payload[7]) if payload[7] is not None else False}
