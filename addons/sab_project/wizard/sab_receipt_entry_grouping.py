"""Consolidate receipt entry only, preserving every native PO/move identity."""
from collections import defaultdict
from math import isfinite
from typing import NamedTuple

from .sab_receipt_move_distribution import _entry_grid_quantity, _entry_move_distribution


class ReceiptGroup(NamedTuple):
    leader: object
    members: tuple
    uom: object
    ordered: float
    received: float
    opened: float

    @property
    def member_ids(self):
        return [row[0].id for row in self.members]

    @property
    def open_count(self):
        return sum(bool(row[1]) for row in self.members)


def _group_key(row, combine):
    line, moves, opened, uom, ordered, received = row
    # Same commercial terms and stock identity. A manually ordered product
    # with a real article code may match other manual lines, never an
    # unverified project or free-stock allocation.
    source = line.sab_purchase_requirement_id
    stock = line.sab_free_stock_article_id
    article = source.supplier_product_id if source else stock
    manual = (not source and not stock and not getattr(line, 'sab_material_allocation_tracked', False)
              and not getattr(line, 'sab_material_allocation_grouped', False)
              and (getattr(line.product_id, 'default_code', '') or '').strip())
    if (not combine or (source and stock) or not (article or manual) or not line.date_planned
            or not all(isfinite(x) for x in (line.price_unit, line.discount))
            or _entry_grid_quantity(received, uom.rounding) > _entry_grid_quantity(ordered, uom.rounding)
            or any(getattr(line, key) for key in ('analytic_distribution', 'move_dest_ids',
                   'orderpoint_id', 'sale_line_id', 'route_id', 'product_packaging_id',
                   'packaging_uom_id', 'product_no_variant_attribute_value_ids') if key in line._fields)):
        return ('single', line.id)
    terms = tuple((key, tuple(sorted(getattr(line, key).ids)))
                  for key in ('tax_ids', 'taxes_id') if key in line._fields)
    identity = ('supplier', article.id) if article else ('manual', manual)
    return ('compatible', line.order_id.id, identity,
            line.product_id.id, line.product_uom_id.id, uom.id, line.name,
            line.price_unit, line.discount, line.date_planned, terms)


def receipt_groups(rows, combine=True):
    """Keep closed members in cumulative figures but never as booking targets."""
    buckets = defaultdict(list)
    seen = set()
    for row in sorted(rows, key=lambda row: row[0].id):
        if row[0].id in seen:
            raise ValueError('Doppelte Bestellposition im Wareneingang.')
        seen.add(row[0].id)
        buckets[_group_key(row, combine)].append(row)
    result = []
    for members in buckets.values():
        active = [row for row in members if row[1]]
        if not active:
            continue
        unit = active[0][3]
        amounts = [float(sum(_entry_grid_quantity(row[index], unit.rounding) for row in members))
                   for index in (4, 5, 2)]
        result.append(ReceiptGroup(active[0][0], tuple(members), unit, *amounts))
    return result


def distribute_group_deliveries(rows, groups, quantities):
    """Stable native PO line order, then existing native move distribution.

    Ambiguous excess needs an explicit individual-line booking instead.
    """
    result = {row[0].id: 0.0 for row in rows}
    if set(quantities) != {group.leader.id for group in groups}:
        raise ValueError('Bestellgruppen sind unvollständig.')
    for group in groups:
        qty = quantities[group.leader.id]
        capacities = [(row[0].id, row[2]) for row in group.members if row[1]]
        if group.open_count > 1 and _entry_grid_quantity(qty, group.uom.rounding) > _entry_grid_quantity(group.opened, group.uom.rounding):
            raise ValueError('Überlieferung einer Bestellgruppe bitte den Einzelpositionen zuordnen.')
        result.update(_entry_move_distribution(capacities, qty, group.opened, group.uom.rounding))
    return result
