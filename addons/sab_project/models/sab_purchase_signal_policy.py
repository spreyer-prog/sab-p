"""Pure article-approval policy; no Odoo ORM, writes or implicit permissions.

The caller must supply server-derived identifiers, current rules and quantities
converted to the product's reference UoM, without rounding away an excess.
An approval key is not a credential: only a protected, persisted decision may
be checked against it. This module alone does not enforce a purchase action.
"""
from decimal import Decimal, InvalidOperation


def _decimal(value):
    if isinstance(value, bool):
        raise ValueError('Ungültige Menge')
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as error:
        raise ValueError('Ungültige Menge') from error
    if not result.is_finite() or result < 0:
        raise ValueError('Ungültige Menge')
    return result


def _identifier(value):
    if type(value) is not int or value <= 0:
        raise ValueError('Fehlende oder ungültige Zuordnung')
    return value


def required_role(signal, quantity, maximum=None):
    """Return None, 'purchasing_manager' or 'management'; invalid data fails closed."""
    quantity = _decimal(quantity)
    if quantity <= 0:
        raise ValueError('Bestellmenge muss größer null sein')
    if signal == 'green':
        return None
    if signal == 'yellow':
        limit = _decimal(maximum)
        if limit <= 0:
            raise ValueError('Gelbe Höchstmenge muss größer null sein')
        return 'purchasing_manager' if quantity > limit else None
    if signal == 'red':
        return 'management'
    raise ValueError('Unbekannte Artikel-Ampel')


def may_decide(required, roles):
    """General purchase approval is deliberately not an article approval."""
    if required == 'management':
        return 'management' in roles
    if required == 'purchasing_manager':
        return bool({'management', 'purchasing_manager'}.intersection(roles))
    return False


def request_reason(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Begründung ist erforderlich')
    return value.strip()


def approval_key(*, company_id, order_id, line_id, product_id, order_uom_id,
                 reference_uom_id, quantity, reference_quantity, signal,
                 maximum=None, rule_revision, line_revision):
    """Exact per-line scope; monotonic revisions must be maintained by the ORM.

    Revisions prevent restoring old values from reviving a stale decision.
    No aggregation across distinct lines is performed here.
    """
    role = required_role(signal, reference_quantity, maximum)
    quantity = _decimal(quantity)
    if quantity <= 0:
        raise ValueError('Bestellmenge muss größer null sein')
    if not role:
        raise ValueError('Keine gesonderte Artikelfreigabe erforderlich')
    ids = tuple(_identifier(value) for value in (
        company_id, order_id, line_id, product_id, order_uom_id,
        reference_uom_id, rule_revision, line_revision))
    # Decimal equality is independent of insignificant trailing zeroes.
    return (*ids, quantity, _decimal(reference_quantity), signal,
            _decimal(maximum) if signal == 'yellow' else None)



def _revision_chain(chain, leaf_id):
    """Validate the leaf-to-root sequence without accepting ambiguous identities."""
    if not isinstance(chain, tuple) or not chain:
        raise ValueError('Mengeneinheitenrevision fehlt')
    seen = set()
    for entry in chain:
        if not isinstance(entry, tuple) or len(entry) != 2:
            raise ValueError('Ungültige Mengeneinheitenrevision')
        unit, revision = map(_identifier, entry)
        if unit in seen:
            raise ValueError('Zyklische Mengeneinheitenrevision')
        seen.add(unit)
    if chain[0][0] != leaf_id:
        raise ValueError('Mengeneinheitenrevision passt nicht zur Mengeneinheit')
    return chain


def approval_key_v2(*, order_revision, order_uom_chain, reference_uom_chain, **scope):
    """Extend v1 with the order revision and both complete UoM revision chains.

    Shared ancestors must have identical suffixes. This detects inconsistent
    observations but does NOT replace locking and refreshing the ORM records.
    """
    base = approval_key(**scope)
    order_revision = _identifier(order_revision)
    source = _revision_chain(order_uom_chain, base[4])
    target = _revision_chain(reference_uom_chain, base[5])
    target_indices = {unit: index for index, (unit, _) in enumerate(target)}
    if source[-1] != target[-1]:
        raise ValueError('Mengeneinheiten haben keine gemeinsame konsistente Referenz')
    for index, (unit, _) in enumerate(source):
        if unit in target_indices and source[index:] != target[target_indices[unit]:]:
            raise ValueError('Widersprüchliche Mengeneinheitenrevision')
    return (*base, order_revision, source, target)


def matches_approval(current_key, approved_key, decision):
    """Reject absent, pending, denied or stale decisions without modifying history."""
    return (decision == 'approved' and current_key is not None
            and approved_key is not None and current_key == approved_key)
