import unittest
from check_purchase_aggregation_pending import TEST, classify


class AggregationProbeEvidence(unittest.TestCase):
    def log(self, failed=0, errors=0, count=1, detail='', start=TEST):
        return (f'Starting {start} ...\n{detail}\n'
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
