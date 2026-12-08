"""Pure group request contract. Current keys must come from the locked resolver."""
import json
from hashlib import sha256

from .sab_purchase_signal_policy import may_decide, request_reason


def _current_group(keys, identity):
    if (not isinstance(identity, tuple) or len(identity) != 3
            or any(type(value) is not int or value <= 0 for value in identity)):
        raise ValueError('Ungültige Artikelgruppe')
    entry = keys.get(identity)
    if not isinstance(entry, tuple) or len(entry) != 2:
        raise ValueError('Keine aktuelle freigabepflichtige Artikelgruppe')
    role, key = entry
    if role not in ('purchasing_manager', 'management') or not isinstance(key, str):
        raise ValueError('Ungültiger Gruppenfreigabeschlüssel')
    payload = json.loads(key)
    if (not isinstance(payload, list) or len(payload) != 10
            or payload[0] != 'sab-purchase-signal-group-v1'
            or payload[1] != list(identity) or payload[6] != role):
        raise ValueError('Gruppenfreigabeschlüssel passt nicht zur Artikelgruppe')
    return {'approval_key': key, 'key_digest': sha256(key.encode('utf-8')).hexdigest(),
            'required_role': role}


def prepare_group_request(keys, identity, reason):
    return dict(_current_group(keys, identity), reason=request_reason(reason), state='pending')


def _matches(keys, identity, stored):
    return all(stored.get(field) == value for field, value in _current_group(keys, identity).items())


def authorize_group_decision(keys, identity, stored, decision, roles):
    if stored.get('state') != 'pending' or decision not in ('approved', 'denied'):
        raise ValueError('Nur ein offener Gruppenantrag darf einmal entschieden werden')
    if not _matches(keys, identity, stored):
        raise ValueError('Der Antrag passt nicht mehr zur aktuellen Artikelgruppe')
    if not isinstance(roles, (set, frozenset)) or not may_decide(stored['required_role'], roles):
        raise PermissionError('Keine Berechtigung für diese Artikelfreigabe')
    return decision


def is_group_approved(keys, identity, stored):
    if stored.get('state') != 'approved':
        return False
    try:
        return _matches(keys, identity, stored)
    except (TypeError, ValueError):
        return False
