"""Private transaction fence for future cooperating procurement writers.

A lock alone cannot refresh a PostgreSQL repeatable-read snapshot. Update a
separate fence row on every acquisition so a stale writer must retry. No
business table is modified here; native Odoo writers are not yet enrolled.
"""


def gate_keys(scopes):
    """One company/product fence across all warehouses and reference units."""
    keys = set()
    for scope in scopes:
        if not isinstance(scope, tuple) or len(scope) != 4:
            raise ValueError('Invalid planning scope')
        if any(type(value) is not int or not 0 < value <= 2147483647 for value in scope):
            raise ValueError('Invalid planning identity')
        keys.add((scope[0], scope[2]))
    if not keys:
        raise ValueError('No planning scopes')
    return tuple(sorted(keys))


def acquire_transaction_gates(cr, scopes):
    """Acquire in canonical order, before reading planning evidence.

    Call once with ALL affected old/new scopes in a single transaction.
    No commit, savepoint, retry or exception conversion: serialization and
    deadlock errors must reach the outer transaction retry/rollback boundary.
    A successful return is NOT authorization or a complete ledger snapshot.
    """
    return acquire_company_product_gates(cr, gate_keys(scopes))


def acquire_company_product_gates(cr, keys):
    """Same private fence for cooperating writers without a warehouse scope."""
    keys = tuple(sorted(set(keys)))
    if not keys or any(
        not isinstance(key, tuple) or len(key) != 2 or any(
            type(value) is not int or not 0 < value <= 2147483647 for value in key
        ) for key in keys
    ):
        raise ValueError('Invalid company/product fence identities')
    for key in keys:
        cr.execute('''INSERT INTO sab_minimum_stock_transaction_gate
                      (company_snapshot_id, product_snapshot_id, flip)
                      VALUES (%s, %s, TRUE)
                      ON CONFLICT (company_snapshot_id, product_snapshot_id)
                      DO UPDATE SET flip = NOT sab_minimum_stock_transaction_gate.flip''', key)
    return keys
