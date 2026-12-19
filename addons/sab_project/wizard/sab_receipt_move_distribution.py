from decimal import Decimal, InvalidOperation


def _entry_grid_quantity(raw, rounding):
    """Canonical stock-unit steps; tolerate only bounded numeric noise.

    Never turn a positive quantity into zero or round a real fraction of a
    unit step. Apply the same rule to the open amount, the entered amount,
    and each native move capacity.
    """
    try:
        value = Decimal(str(raw))
        step = Decimal(str(rounding))
        if not value.is_finite() or value < 0 or not step.is_finite() or step <= 0:
            raise ValueError('Ungültige Bewegungs- oder Liefermenge.')
        count = (value / step).to_integral_value()
        canonical = count * step
        tolerance = min(step * Decimal('1e-7'),
                        max(Decimal('1e-9'), abs(value) * Decimal('1e-12')))
        if (value > 0 and canonical == 0) or abs(value - canonical) > tolerance:
            raise ValueError('Bewegungs- oder Liefermenge passt nicht zur Lagereinheit.')
        return canonical
    except (InvalidOperation, TypeError, OverflowError) as exc:
        raise ValueError('Ungültige Bewegungs- oder Liefermenge.') from exc


def _entry_move_distribution(demands, delivery_qty, open_qty, rounding):
    """Distribute an entered line quantity over its existing direct moves.

    All quantities are in the stock unit. Stable move IDs determine the order;
    a multi-move excess has no unique allocation and must be booked natively.
    Integer unit steps avoid accumulating fractional remainder errors.
    """
    try:
        step = Decimal(str(rounding))
        if not step.is_finite() or step <= 0:
            raise ValueError('Ungültige Lagereinheit.')

        def ticks(raw):
            return int(_entry_grid_quantity(raw, step) / step)

        capacities = {key: ticks(qty) for key, qty in demands}
        if not capacities or len(capacities) != len(demands) or any(qty <= 0 for qty in capacities.values()):
            raise ValueError('Fehlende, doppelte oder leere Restbewegung.')
        expected = ticks(open_qty)
        if sum(capacities.values()) != expected:
            raise ValueError('Restbewegungen stimmen nicht mit der offenen Bestellmenge überein.')
        remaining = ticks(delivery_qty)
        if remaining > expected and len(capacities) != 1:
            raise ValueError('Überlieferung bei mehreren Restbewegungen bitte im nativen Wareneingang zuordnen.')
        result = {}
        for key in sorted(capacities):
            assigned = remaining if len(capacities) == 1 else min(remaining, capacities[key])
            result[key] = float(Decimal(assigned) * step)
            remaining -= assigned
        if remaining:
            raise ValueError('Liefermenge konnte nicht vollständig zugeordnet werden.')
        return result
    except (InvalidOperation, TypeError, OverflowError) as exc:
        raise ValueError('Ungültige Bewegungs- oder Liefermenge.') from exc
