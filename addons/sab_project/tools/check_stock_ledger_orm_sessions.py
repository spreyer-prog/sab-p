"""Real ORM transactions on the disposable Community CI database only.

Unlike the SQL gate probe, this executes the production create path using
separate Odoo environments and two warehouse users with overlapping snapshots.
"""
from contextlib import contextmanager
import os


def require_disposable(env):
    if os.environ.get('SAB_GATE_DISPOSABLE_CI') != 'yes' or env.cr.dbname != 'sab_ci':
        raise RuntimeError('Only the disposable Community CI database is permitted')
    env.cr.execute("SELECT current_database(), current_setting('transaction_isolation')")
    if env.cr.fetchone() != ('sab_ci', 'repeatable read'):
        raise RuntimeError('Unexpected database or isolation level')


@contextmanager
def session(root, uid):
    from odoo import api
    cr = root.registry.cursor()
    try:
        env = api.Environment(cr, uid, {'lang': 'en_US', 'allowed_company_ids': root.company.ids})
        require_disposable(env)
        cr.execute("SET LOCAL lock_timeout = '2s'")
        cr.execute("SET LOCAL statement_timeout = '15s'")
        yield env
    finally:
        cr.rollback()
        cr.close()


def entry(product, kind, quantity, project=False, native=False):
    legacy, native_id = product
    return {'odoo_product_id' if native else 'product_id': native_id if native else legacy,
            'movement_type': kind, 'quantity': quantity, 'unit': 'pcs', 'project_id': project}


def rows(env, product):
    return env['sab.stock.movement'].search([('odoo_product_id', '=', product[1])])


def balance(env, product, project=None):
    entries = rows(env, product)
    if project is not None:
        entries = entries.filtered(lambda r: r.project_id.id == project)
    total = lambda kind: sum(entries.filtered(lambda r: r.movement_type == kind).mapped('quantity'))
    return total('receipt') - total('issue'), total('reserve') - total('release')


def post(env, product, kind, quantity, project=False, native=False):
    row = env['sab.stock.movement'].create(entry(product, kind, quantity, project, native))
    assert row.user_id.id == env.uid and row.quantity == quantity
    env.flush_all()
    return row.id


def expect_db_error(callback, code):
    from psycopg2 import Error
    try:
        callback()
    except Error as error:
        if error.pgcode != code:
            raise
    else:
        raise AssertionError('Expected PostgreSQL error ' + code)


def expect_business_error(callback):
    from odoo.exceptions import ValidationError
    try:
        callback()
    except ValidationError:
        return
    raise AssertionError('Expected stock allocation validation error')


def stale_case(root, users, product, first, second, allowed, expected, project=False):
    """The second ORM request starts before the first transaction commits."""
    with session(root, users[0]) as a, session(root, users[1]) as b:
        before = balance(b, product)
        first_id = post(a, product, first[0], first[1], project)
        a.cr.commit()
        assert balance(b, product) == before
        expect_db_error(lambda: post(b, product, second[0], second[1], project, native=True), '40001')
    with session(root, users[1]) as fresh:
        before_ids = rows(fresh, product).ids
        expect_business_error(lambda: post(fresh, product, second[0], second[1], project, native=True))
        assert rows(fresh, product).ids == before_ids
        second_id = post(fresh, product, second[0], allowed, project, native=True)
        fresh.cr.commit()
    with session(root, users[0]) as verify:
        assert balance(verify, product) == expected
        actual = {r.id: r.user_id.id for r in rows(verify, product)}
        assert actual[first_id] == users[0] and actual[second_id] == users[1]
        if project:
            assert balance(verify, product, project)[1] == 0
    print('LIVE_LEDGER_STALE_PASS:', first[0], second[0], expected, flush=True)


def held_gate_case(root, users, product):
    with session(root, users[0]) as a, session(root, users[1]) as b:
        assert balance(b, product) == (10, 0)
        post(a, product, 'reserve', 6)
        expect_db_error(lambda: post(b, product, 'reserve', 6, native=True), '55P03')
        a.cr.rollback()
    with session(root, users[1]) as fresh:
        assert balance(fresh, product) == (10, 0)
        post(fresh, product, 'reserve', 6, native=True)
        fresh.cr.commit()
    with session(root, users[0]) as verify:
        assert balance(verify, product) == (10, 6)
        assert len(rows(verify, product)) == 2
    print('LIVE_LEDGER_HELD_ROLLBACK_PASS', flush=True)


def run(env):
    require_disposable(env)
    from odoo.fields import Command
    groups = [env.ref('base.group_user').id, env.ref('sab_project.group_sab_warehouse').id]
    users = []
    for suffix in ('a', 'b'):
        user = env['res.users'].create({'name': 'SYN Ledger warehouse ' + suffix,
            'login': 'sab_ledger_ci_' + suffix, 'lang': 'en_US', 'group_ids': [Command.set(groups)]})
        assert not user.has_group('base.group_system')
        assert user.has_group('sab_project.group_sab_warehouse')
        users.append(user.id)
    projects = env['project.project'].create([{'name': 'SYN Ledger project A'}, {'name': 'SYN Ledger project B'}])
    project_a, project_b = projects.ids
    products = []
    for suffix in ('reserve', 'issue', 'release', 'held'):
        product = env['sab.product'].create({'name': 'SYN Live ledger ' + suffix})
        identity = (product.id, product.odoo_product_id.id)
        assert identity[1]
        env['sab.stock.movement'].create(dict(entry(identity, 'receipt', 10), unit_cost=5))
        products.append(identity)
    env['sab.stock.movement'].create([entry(products[2], 'reserve', 6, project_a),
                                     entry(products[2], 'reserve', 4, project_b)])
    env.cr.commit()  # Only synthetic fixtures in the explicitly guarded disposable DB.
    stale_case(env, users, products[0], ('reserve', 6), ('reserve', 6), 4, (10, 10))
    stale_case(env, users, products[1], ('reserve', 6), ('issue', 5), 4, (6, 6))
    stale_case(env, users, products[2], ('release', 4), ('release', 4), 2, (10, 4), project_a)
    with session(env, users[1]) as verify:
        assert balance(verify, products[2], project_b)[1] == 4
    held_gate_case(env, users, products[3])
    print('LIVE_LEDGER_ORM_SESSIONS_PASS: four independent real ORM scenarios', flush=True)


if 'env' in globals():
    run(env)
