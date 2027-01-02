"""Transaction fence for the actual (global) SAB-P journal product identity.

A lock alone cannot refresh a repeatable-read snapshot. Change a private row
on every acquisition; stale writers must retry the entire transaction.
"""


def acquire_stock_ledger_gates(cr, keys):
    keys = tuple(sorted(set(keys)))
    if not keys or any(
        not isinstance(key, tuple) or len(key) != 2
        or key[0] not in ('legacy', 'native')
        or type(key[1]) is not int or not 0 < key[1] <= 2147483647
        for key in keys
    ):
        raise ValueError('Invalid stock journal fence identities')
    for key in keys:
        cr.execute('''INSERT INTO sab_stock_ledger_gate
                      (identity_kind, product_snapshot_id, flip)
                      VALUES (%s, %s, TRUE)
                      ON CONFLICT (identity_kind, product_snapshot_id)
                      DO UPDATE SET flip = NOT sab_stock_ledger_gate.flip''', key)
    return keys
