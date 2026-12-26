"""Switch receipt entry views without losing or reallocating entered quantities."""
from .sab_receipt_move_distribution import _entry_grid_quantity
from .sab_receipt_entry_grouping import distribute_group_deliveries


def transfer_group_entries(rows, old_groups, new_groups, states):
    """Return transient (delivery, skipped, previous) states by new leader.

    Compare both active quantities and the reversible skip buffer in native
    purchase-line identities. Never silently change an individual allocation
    to the automatic grouped distribution. Excess needs an unambiguous line.
    No approval or persistent stock state is transferred.
    """
    if set(states) != {group.leader.id for group in old_groups}:
        raise ValueError('Bestellgruppen sind unvollständig.')
    quantities, previous, skipped = {}, {}, {}
    for group in old_groups:
        key = group.leader.id
        delivery, is_skipped, prior = states[key]
        step = group.uom.rounding
        delivery = _entry_grid_quantity(delivery, step)
        prior = _entry_grid_quantity(prior, step)
        if (is_skipped and delivery) or (not is_skipped and prior):
            raise ValueError('Zurückgestellte Liefermengen sind widersprüchlich.')
        quantities[key] = delivery
        previous[key] = prior
        for row in group.members:
            if row[1]:
                skipped[row[0].id] = bool(is_skipped)

    native = distribute_group_deliveries(rows, old_groups, quantities)
    native_previous = distribute_group_deliveries(rows, old_groups, previous)
    result = {}
    for group in new_groups:
        ids = [row[0].id for row in group.members if row[1]]
        flags = {skipped[key] for key in ids}
        if len(flags) != 1:
            raise ValueError('Einzeln zurückgestellte Positionen bitte einzeln weiterbearbeiten oder vor dem Zusammenfassen wiederherstellen.')
        step = group.uom.rounding
        delivery = sum(_entry_grid_quantity(native[key], step) for key in ids)
        prior = sum(_entry_grid_quantity(native_previous[key], step) for key in ids)
        result[group.leader.id] = (float(delivery), flags.pop(), float(prior))

    reconstructed = distribute_group_deliveries(rows, new_groups, {k: v[0] for k, v in result.items()})
    reconstructed_previous = distribute_group_deliveries(rows, new_groups, {k: v[2] for k, v in result.items()})
    for line, moves, opened, uom, ordered, received in rows:
        key = line.id
        step = uom.rounding
        if any(_entry_grid_quantity(before[key], step) != _entry_grid_quantity(after[key], step)
               for before, after in ((native, reconstructed), (native_previous, reconstructed_previous))):
            raise ValueError('Die individuelle Mengenzuordnung würde sich ändern. Bitte Einzelpositionen weiterbearbeiten oder bewusst alle offenen Mengen wiederherstellen.')
    return result
