import unittest
from check_purchase_aggregation_pending import TEST, classify


class AggregationProbeEvidence(unittest.TestCase):
    checkpoint = 'INFO sab_ci odoo.test: SAB_NATIVE_AGGREGATION_E2E: receipt-return-recovery-bill verified'

    def log(self, failed=0, errors=0, count=1, detail='', start=TEST, checkpoint=True):
        marker = self.checkpoint if checkpoint else ''
        return (f'Starting {start} ...\n{marker}\n{detail}\n'
                f'{failed} failed, {errors} error(s) of {count} tests when loading database')

    def test_pass_requires_actual_test_and_success(self):
        self.assertEqual(classify(self.log(), 0), 'PASS')

    def test_exact_known_failure_remains_explicit(self):
        detail = 'AssertionError: 7 != 3 : SAB_NATIVE_AGGREGATION: expected 3, observed 7'
        self.assertEqual(classify(self.log(failed=1, detail=detail), 1), 'KNOWN_FAIL_7_INSTEAD_OF_3')

    def test_unrelated_failure_rejected(self):
        with self.assertRaises(ValueError):
            classify(self.log(failed=1, detail='AssertionError: 6 != 7'), 1)

    def test_wrong_count_rejected(self):
        with self.assertRaises(ValueError):
            classify(self.log(failed=1, detail='AssertionError: SAB_NATIVE_AGGREGATION: expected 3, observed 5'), 1)

    def test_missing_skipped_or_multiple_tests_rejected(self):
        for log in (self.log(start='Other.test_other'), self.log(count=2), self.log(detail='SKIP: Test fixture'), self.log() + '\n' + self.log()):
            with self.subTest(log=log), self.assertRaises(ValueError):
                classify(log, 0)

    def test_exit_mismatch_and_error_rejected(self):
        for log, status in ((self.log(), 1), (self.log(errors=1), 1), (self.log(failed=1, detail='AssertionError: SAB_NATIVE_AGGREGATION: expected 3, observed 7'), 0)):
            with self.subTest(log=log), self.assertRaises(ValueError):
                classify(log, status)

    def test_lifecycle_checkpoint_required_even_for_known_gap(self):
        detail = 'AssertionError: 7 != 3 : SAB_NATIVE_AGGREGATION: expected 3, observed 7'
        for log, status in ((self.log(checkpoint=False), 0),
                            (self.log(failed=1, detail=detail, checkpoint=False), 1),
                            (self.log(detail=self.checkpoint), 0),
                            (self.checkpoint + '\n' + self.log(checkpoint=False), 0),
                            (self.log(failed=1, detail=detail + '\n' + self.checkpoint, checkpoint=False), 1)):
            with self.subTest(log=log), self.assertRaises(ValueError):
                classify(log, status)


class CrossProjectAggregationProbeEvidence(unittest.TestCase):
    checkpoint = AggregationProbeEvidence.checkpoint
    log = AggregationProbeEvidence.log
    # Separate marker and exact test identity, never substitute cabinet evidence.
    cross_test = 'TestSabCrossProjectAggregationPending.test_pending_cross_project_aggregation'
    cross_checkpoint = 'INFO sab_ci odoo.test: SAB_CROSS_PROJECT_AGGREGATION_E2E: two-project-receipt-topup verified'
    cross_failure = 'AssertionError: 2 != 1 : SAB_CROSS_PROJECT_AGGREGATION: expected 1, observed 2'

    def cross_log(self, **kwargs):
        kwargs.setdefault('start', self.cross_test)
        return self.log(**kwargs).replace(self.checkpoint, self.cross_checkpoint)

    def test_cross_project_pass_and_known_gap(self):
        self.assertEqual(classify(self.cross_log(), 0, case='cross-project'), 'PASS')
        self.assertEqual(classify(self.cross_log(failed=1, detail=self.cross_failure), 1, case='cross-project'), 'KNOWN_FAIL_2_INSTEAD_OF_1')

    def test_cross_project_evidence_cannot_be_substituted(self):
        for log, case in ((self.log(), 'cross-project'), (self.cross_log(), 'cabinet'), (self.cross_log(start=TEST), 'cross-project')):
            with self.subTest(case=case), self.assertRaises(ValueError):
                classify(log, 0, case=case)

    def test_cross_project_lifecycle_and_exact_failure_required(self):
        for log, status in ((self.cross_log(checkpoint=False), 0),
                            (self.cross_log(failed=1, detail=self.cross_failure, checkpoint=False), 1),
                            (self.cross_log(failed=1, detail=self.cross_failure.replace('observed 2', 'observed 3')), 1),
                            (self.cross_log(failed=1, detail=self.cross_failure), 0),
                            (self.cross_log(detail=self.cross_checkpoint), 0),
                            (self.cross_log(errors=1), 1)):
            with self.subTest(log=log), self.assertRaises(ValueError):
                classify(log, status, case='cross-project')


class MixedAggregationProbeEvidence(unittest.TestCase):
    checkpoint = AggregationProbeEvidence.checkpoint
    log = AggregationProbeEvidence.log
    mixed_test = 'TestSabNativeAggregationPending.test_pending_native_mixed_project_stock'
    mixed_checkpoint = 'INFO sab_ci odoo.test: SAB_MIXED_AGGREGATION_E2E: project-stock-receipt-return verified'
    mixed_failure = 'AssertionError: 2 != 1 : SAB_MIXED_AGGREGATION: expected 1, observed 2'

    def mixed_log(self, **kwargs):
        kwargs.setdefault('start', self.mixed_test)
        return self.log(**kwargs).replace(self.checkpoint, self.mixed_checkpoint)

    def test_mixed_success_and_known_gap(self):
        self.assertEqual(classify(self.mixed_log(), 0, case='mixed'), 'PASS')
        self.assertEqual(classify(self.mixed_log(failed=1, detail=self.mixed_failure), 1, case='mixed'),
                         'KNOWN_FAIL_MIXED_2_INSTEAD_OF_1')

    def test_mixed_missing_checkpoint_or_wrong_count_rejected(self):
        for log, status in ((self.mixed_log(checkpoint=False), 0),
                            (self.mixed_log(failed=1, detail=self.mixed_failure, checkpoint=False), 1),
                            (self.mixed_log(failed=1, detail=self.mixed_failure.replace('observed 2', 'observed 3')), 1),
                            (self.mixed_log(detail=self.mixed_checkpoint), 0),
                            (self.mixed_log(failed=1, detail=self.mixed_failure), 0)):
            with self.subTest(log=log), self.assertRaises(ValueError):
                classify(log, status, case='mixed')

    def test_mixed_evidence_cannot_be_substituted(self):
        for case in ('cabinet', 'cross-project'):
            with self.subTest(case=case), self.assertRaises(ValueError):
                classify(self.mixed_log(), 0, case=case)
