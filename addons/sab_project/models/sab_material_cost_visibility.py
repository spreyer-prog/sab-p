"""Presentation-only cost completeness for material comparison dialogs.

A positive active quantity with zero EK has no confirmed price. Never turn
that into a saving. This does not change stored accounting values or approvals.
"""
from .sab_material_logic import cost_delta
from .sab_material_matrix_costs import _amount as known_amount


def has_unpriced_rows(rows):
    return rows is not None and any(known_amount(rows, optional) is None
                                    for optional in (False, True))


def review_cost_visibility(baseline, current, baseline_known):
    """Only binding material is shown in the release cost dialog."""
    offer = known_amount(baseline if baseline_known else None, False)
    now = known_amount(current, False)
    return offer is not None, now is not None


def visible_delta(current, reference):
    if current is None or reference is None:
        return {'delta': None, 'percent': None}
    return cost_delta(current, reference)


def reference_price_missing(reference):
    return bool(reference['known'] and reference['matched']
                and not reference['removed'] and reference['quantity'] > 0
                and not reference['unit_price'])


def visible_reference_amount(reference, optional=False):
    if not reference['known']:
        return None
    if bool(reference['optional']) == optional and reference_price_missing(reference):
        return None
    return reference['optional_amount' if optional else 'amount']
