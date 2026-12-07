"""Isolated checks for the integration evidence parser; no Odoo runtime."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('sab_integration_log', Path(__file__).with_name('check_odoo_integration_log.py'))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class TestIntegrationLog(unittest.TestCase):
    expected = {'TestA.test_one', 'TestA.test_two'}
    starts = 'Starting TestA.test_one ...\nStarting TestA.test_two ...\n'

    def summary(self, count=2, failures=0, errors=0):
        return f'{failures} failed, {errors} error(s) of {count} tests when loading database \'sab_ci\'\n'

    def test_complete_run(self):
        self.assertEqual(checker.verify(self.starts + self.summary(), self.expected), 2)

    def test_no_result(self):
        with self.assertRaises(ValueError):
            checker.verify(self.starts + 'Registry loaded', self.expected)

    def test_zero_tests(self):
        with self.assertRaises(ValueError):
            checker.verify(self.summary(0), self.expected)

    def test_missing_method_even_with_enough_tests(self):
        with self.assertRaisesRegex(ValueError, 'Missing test execution'):
            checker.verify('Starting TestA.test_one ...\n' + self.summary(3), self.expected)

    def test_count_smaller_than_expected(self):
        with self.assertRaisesRegex(ValueError, 'counted only'):
            checker.verify(self.starts + self.summary(1), self.expected)

    def test_failed_or_error_result(self):
        for failures, errors in ((1, 0), (0, 1)):
            with self.subTest(failures=failures, errors=errors):
                with self.assertRaisesRegex(ValueError, 'reported'):
                    checker.verify(self.starts + self.summary(failures=failures, errors=errors), self.expected)

    def test_halted_or_skipped(self):
        for marker in ('Test suite halted', 'Remaining tests will be skipped', 'SKIP: TestA.test_two'):
            with self.subTest(marker=marker):
                with self.assertRaisesRegex(ValueError, 'skipped or halted'):
                    checker.verify(self.starts + marker + '\n' + self.summary(), self.expected)

    def test_mixed_runs_are_not_evidence(self):
        with self.assertRaisesRegex(ValueError, 'one Odoo test result'):
            checker.verify(self.starts + self.summary(errors=1) + self.starts + self.summary(), self.expected)

    def test_markers_after_summary_do_not_count(self):
        with self.assertRaisesRegex(ValueError, 'Missing test execution'):
            checker.verify(self.summary() + self.starts, self.expected)

    def test_extract_expected_methods(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / 'test_a.py').write_text('class TestA(Base):\n    def test_one(self): pass\n    def test_two(self): pass\n    def helper(self): pass\n', encoding='utf-8')
            self.assertEqual(checker.expected_tests(path, {'test_a.py': 'TestA'}), self.expected)
            with self.assertRaises(ValueError):
                checker.expected_tests(path, {'test_a.py': 'TestMissing'})
            (path / 'test_a.py').write_text('class TestA(Base):\n    def test_one(self): pass\n    def test_one(self): pass\n', encoding='utf-8')
            with self.assertRaises(ValueError):
                checker.expected_tests(path, {'test_a.py': 'TestA'})

    def test_empty_expected_is_rejected(self):
        with self.assertRaises(ValueError):
            checker.verify(self.summary(), set())


if __name__ == '__main__':
    unittest.main()
