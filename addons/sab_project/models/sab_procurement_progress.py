"""Physical progress must never hide a missing zero-EK material position."""


def procurement_progress_percent(total_value, secured_value, ratios, all_priced):
    """Use EK weighting only with complete positive price coverage.

    Ratios are per material position, not sums of incompatible units.
    Only individually fulfilled positive-demand positions may yield 100%.
    Keep an incomplete weighted result visibly below 100% at two decimals.
    """
    if not ratios:
        return 0.0
    if all(ratio >= 1.0 for ratio in ratios):
        return 100.0
    if all_priced and total_value > 0.0:
        percent = secured_value / total_value * 100.0
    else:
        percent = sum(ratios) / len(ratios) * 100.0
    return min(max(percent, 0.0), 99.99)
