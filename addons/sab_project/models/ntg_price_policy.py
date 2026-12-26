"""The saved Nachtragsaufschlag is a multiplier, not an additional margin.

Historical rows retain their original price algorithm. A current NTG row uses
its order's factor exactly once; a normal LV row never uses that factor.
"""
from math import isfinite


def ntg_multiplier(enabled, is_ntg, factor):
    if not enabled or not is_ntg:
        return 1.0
    if not isfinite(factor) or factor <= 0.0:
        raise ValueError("Der Nachtragsaufschlag muss ein positiver Faktor sein.")
    return factor
