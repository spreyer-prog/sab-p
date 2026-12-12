"""Test the diagnostic classifier, not the Odoo business process."""
import importlib.util
import unittest
import subprocess
import sys
import tempfile
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "pending_check", Path(__file__).with_name("check_minimum_stock_pending.py"))
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


def log(failed=0, errors=0, count=2, markers=(), skip=False):
    lines = [f"INFO Starting {CHECK.CLASS}.{method} ..." for method in CHECK.PROBES]
    lines.extend(f"ERROR AssertionError: 20.0 != 15.0 : SAB_SHARED_TOPUP_{label}: expected 15, observed 20.0" for label in markers)
    if skip:
        lines.append("Remaining tests will be skipped")
    lines.append(f"INFO {failed} failed, {errors} error(s) of {count} tests when loading database 'sab_ci'")
    return "\n".join(lines)


class TestPendingLog(unittest.TestCase):
    def test_passes_both(self):
        self.assertEqual(set(CHECK.classify(log(), 0).values()), {"PASS"})

    def test_known_failures_are_distinguished_from_pass(self):
        result = CHECK.classify(log(failed=2, markers=("BATCH", "SEQUENTIAL")), 1)
        self.assertEqual(set(result.values()), {"KNOWN_FAIL_20_INSTEAD_OF_15"})

    def test_mixed_result(self):
        result = CHECK.classify(log(failed=1, markers=("BATCH",)), 1)
        self.assertEqual(result["test_pending_shared_topup_batch"], "KNOWN_FAIL_20_INSTEAD_OF_15")
        self.assertEqual(result["test_pending_shared_topup_sequential_rfq"], "PASS")

    def test_unknown_failure_is_not_accepted(self):
        with self.assertRaises(ValueError):
            CHECK.classify(log(failed=1), 1)
        with self.assertRaises(ValueError):
            CHECK.classify(log(failed=1, markers=("BATCH",)).replace("observed 20.0", "observed 21.0"), 1)

    def test_errors_skips_and_missing_methods_are_rejected(self):
        for invalid in (log(errors=1), log(skip=True), log(count=1),
                        log().replace("Starting", "Not started")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                CHECK.classify(invalid, 1)

    def test_inconsistent_exit_is_rejected(self):
        with self.assertRaises(ValueError):
            CHECK.classify(log(), 1)
        with self.assertRaises(ValueError):
            CHECK.classify(log(failed=1, markers=("BATCH",)), 0)

    def test_multiple_summaries_or_duplicate_starts_are_rejected(self):
        with self.assertRaises(ValueError):
            CHECK.classify(log() + "\n" + log(), 0)
        with self.assertRaises(ValueError):
            CHECK.classify(log().splitlines()[0] + "\n" + log(), 0)


    def test_strict_gate_rejects_known_failure_and_incomplete_result(self):
        CHECK.require_pass(CHECK.classify(log(), 0))
        for result in (CHECK.classify(log(failed=1, markers=("BATCH",)), 1), {},
                       {"test_pending_shared_topup_batch": "PASS"}):
            with self.assertRaises(ValueError):
                CHECK.require_pass(result)

    def test_cli_gate_returns_nonzero_on_regression(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "probe.log"
            for content, status, expected in ((log(), 0, 0), (log(failed=1, markers=("BATCH",)), 1, 1)):
                path.write_text(content, encoding="utf-8")
                result = subprocess.run([sys.executable, CHECK.__file__, str(path), str(status), "--require-pass"], capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                if expected:
                    self.assertIn("KNOWN_FAIL_20_INSTEAD_OF_15", result.stdout)


if __name__ == "__main__":
    unittest.main()
