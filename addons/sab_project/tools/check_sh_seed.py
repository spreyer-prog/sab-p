"""Use once on the pristine development fixture in a fresh odoo-bin shell --workers=0."""
from odoo.tests.shell import run_tests

if not env['sab.batch.import']._sab_is_test_database():
    raise RuntimeError('Only the authorized development database is allowed')


def snapshot():
    key = env['ir.config_parameter'].sudo().get_param('sab_project.dev.synthetic_bootstrap_v1')
    if not key:
        raise RuntimeError('No automatic import marker')
    ids = list(map(int, key.split(':')[1].split(',')))
    return env['sale.order'].browse(ids).exists().read(
        ['name', 'state', 'write_date', 'amount_total', 'invoice_ids', 'sab_bom_ids'])


before = snapshot()
env.cr.rollback()
report = run_tests(env, 'sab_dev_seed/sab_project:TestDevelopmentOffers.test_imported_article_to_xrechnung',
                   modules=['sab_project'])
env.cr.rollback()
env.invalidate_all(flush=False)
if len(before) != 2 or before != snapshot():
    raise RuntimeError('Unexpected changes to sample offers')
if not report or report.testsRun != 1 or report.skipped or not report.wasSuccessful():
    raise RuntimeError('Seed acceptance check failed')
print('SAB_DEV_SEED_PASS', [row['name'] for row in before], 'rollback OK')
