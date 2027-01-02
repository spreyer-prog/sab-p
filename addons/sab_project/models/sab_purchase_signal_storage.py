"""Pure storage/transition contract for the pending article approval model.

Only server-derived data may enter these helpers. The ORM must hold the
appropriate locks, check record access and persist actual actors and times.
A serialized key is a reference, never a permission token.
"""
import json
from decimal import Decimal

from .sab_purchase_signal_policy import approval_key, approval_key_v2, may_decide, request_reason, required_role


def _validated_key(key):
    if not isinstance(key, tuple) or len(key) not in (12, 15):
        raise ValueError('Ungültiger Artikelfreigabeschlüssel')
    company, order, line, product, uom, reference_uom, rule, revision, qty, ref_qty, signal, limit = key[:12]
    if signal == 'red' and limit is not None:
        raise ValueError('Rote Artikel haben keine gelbe Höchstmenge')
    scope = dict(company_id=company, order_id=order, line_id=line,
        product_id=product, order_uom_id=uom, reference_uom_id=reference_uom,
        rule_revision=rule, line_revision=revision, quantity=qty,
        reference_quantity=ref_qty, signal=signal, maximum=limit)
    if len(key) == 15:
        return approval_key_v2(**scope, order_revision=key[12],
                               order_uom_chain=key[13], reference_uom_chain=key[14])
    return approval_key(**scope)


def _decimal_token(value):
    # Decimal.normalize() obeys the current Decimal precision and may round
    # distinct quantities to the same key. Use the exact coefficient instead.
    sign, digits, exponent = value.as_tuple()
    coefficient = ''.join(str(digit) for digit in digits)
    stripped = coefficient.rstrip('0')
    return ('-' if sign else '') + stripped + 'e' + str(exponent + len(coefficient) - len(stripped))


def encode_key(key):
    """Versioned canonical text suitable for a protected ORM Char/Text field."""
    validated = _validated_key(key)
    version = 'sab-purchase-signal-v2' if len(validated) == 15 else 'sab-purchase-signal-v1'
    return json.dumps([version, *(
        _decimal_token(value) if isinstance(value, Decimal) else value
        for value in validated)], separators=(',', ':'), ensure_ascii=True)


def _role(key):
    validated = _validated_key(key)
    return required_role(validated[10], validated[9], validated[11])


def prepare_request(current_key, reason):
    """Data to persist for a new pending request; actor/time are ORM-owned."""
    return {'approval_key': encode_key(current_key), 'required_role': _role(current_key),
            'reason': request_reason(reason), 'state': 'pending'}


def authorize_decision(current_key, stored_key, stored_state, decision, roles):
    """Validate one pending -> approved/denied transition, or fail closed.

    Call under a lock with an authenticated actor's real roles. No writes or
    locks occur here; a stale, rejected or approved request is not reopened.
    """
    if stored_state != 'pending' or decision not in ('approved', 'denied'):
        raise ValueError('Nur ein offener Antrag darf einmal entschieden werden')
    if not isinstance(stored_key, str) or stored_key != encode_key(current_key):
        raise ValueError('Der Antrag passt nicht mehr zur aktuellen Bestellposition')
    if not isinstance(roles, (set, frozenset)) or not may_decide(_role(current_key), roles):
        raise PermissionError('Keine Berechtigung für diese Artikelfreigabe')
    return decision


def is_approved(current_key, stored_key, stored_state):
    """Only a matching, protected and explicitly approved record is usable."""
    if stored_state != 'approved' or not isinstance(stored_key, str):
        return False
    try:
        return stored_key == encode_key(current_key)
    except (TypeError, ValueError):
        return False
