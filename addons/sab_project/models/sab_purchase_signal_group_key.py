"""Pure versioned group scope; not an approval or a membership lock.

The caller must supply every non-display line under transaction-held locks.
Membership revisions must advance on membership changes, including restoration.
Existing V2 single-line decisions are deliberately not group decisions.
"""
import json
from hashlib import sha256
from typing import NamedTuple

from .sab_purchase_signal_aggregate import SignalDemand, aggregate_signal_demand, _positive
from .sab_purchase_signal_policy import _identifier, _revision_chain


class SignalMember(NamedTuple):
    demand: SignalDemand
    order_uom_id: int
    quantity: object
    rule_revision: int
    line_revision: int
    order_revision: int
    membership_revision: int
    order_uom_chain: tuple
    reference_uom_chain: tuple


def _ratio(value):
    return [value.numerator, value.denominator]


def group_approval_keys(members):
    """Return {group identity: (required role, canonical key)} for gated groups.

    No persistence, authorization or conversion is performed here. The exact
    reference quantities must already have been derived by the locked resolver.
    Validate even green groups so inconsistent snapshots cannot be ignored.
    """
    return _group_scope_keys(members, include_ungated=False)


def _group_scope_keys(members, *, include_ungated):
    members = tuple(members)
    if any(not isinstance(member, SignalMember) for member in members):
        raise ValueError('Ungültiger Gruppenstand')
    groups = aggregate_signal_demand(member.demand for member in members)
    order_stamps = {}
    group_stamps = {}
    unit_stamps = {}
    line_tokens = {}
    for member in members:
        row = member.demand
        for value in (member.order_uom_id, member.rule_revision, member.line_revision,
                      member.order_revision, member.membership_revision):
            _identifier(value)
        source = _revision_chain(member.order_uom_chain, member.order_uom_id)
        target = _revision_chain(member.reference_uom_chain, row.reference_uom_id)
        if source[-1] != target[-1]:
            raise ValueError('Mengeneinheiten haben keine gemeinsame Referenz')
        for chain in (source, target):
            for index, (unit, _) in enumerate(chain):
                suffix = chain[index:]
                if unit_stamps.setdefault(unit, suffix) != suffix:
                    raise ValueError('Widersprüchliche Mengeneinheitenrevision')
        order_stamp = (member.order_revision, member.membership_revision)
        if order_stamps.setdefault(row.order_id, order_stamp) != order_stamp:
            raise ValueError('Widersprüchliche Bestellrevision')
        identity = (row.company_id, row.order_id, row.product_id)
        group_stamp = (member.rule_revision, target)
        if group_stamps.setdefault(identity, group_stamp) != group_stamp:
            raise ValueError('Widersprüchliche Artikelrevision')
        line_tokens[row.line_id] = [row.line_id, member.line_revision,
            member.order_uom_id, _ratio(_positive(member.quantity)),
            _ratio(_positive(row.reference_quantity)), source]
    result = {}
    for identity, group in groups.items():
        if group.required_role is None and not include_ungated:
            continue
        payload = ['sab-purchase-signal-group-v1', identity,
            order_stamps[identity[1]], group_stamps[identity],
            group.reference_uom_id, group.signal, group.required_role,
            _ratio(group.maximum) if group.maximum is not None else None,
            _ratio(group.total), [line_tokens[line] for line in group.line_ids]]
        result[identity] = (group.required_role, json.dumps(payload, separators=(',', ':')))
    return result


def dispatch_signal_digest(members, *, company_id, order_id, order_revision,
                           membership_revision):
    """Fingerprint the complete signal scope of exactly one locked order.

    Include green and within-limit yellow groups, not just approval keys.
    Empty orders still have an explicit identity and revision. The caller must
    supply all non-display members and current header revisions. This digest
    is NOT an approval, a document-content hash or a permission to send.
    """
    header = tuple(map(_identifier, (company_id, order_id, order_revision,
                                     membership_revision)))
    members = tuple(members)
    for member in members:
        if not isinstance(member, SignalMember) or not isinstance(member.demand, SignalDemand):
            raise ValueError('Ungültiger Versand-Gruppenstand')
        if (member.demand.company_id, member.demand.order_id, member.order_revision,
                member.membership_revision) != header:
            raise ValueError('Versand-Gruppenstand passt nicht zur Bestellung')
    keys = _group_scope_keys(members, include_ungated=True)
    payload = ['sab-purchase-dispatch-signal-v1', header,
               [keys[identity][1] for identity in sorted(keys)]]
    return sha256(json.dumps(payload, separators=(',', ':')).encode('utf-8')).hexdigest()
