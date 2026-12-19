"""SQL contract only; no PostgreSQL or concurrency claim."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock

source = Path(__file__).resolve().parents[1] / 'models' / 'sab_minimum_stock_transaction_gate.py'
spec = importlib.util.spec_from_file_location('minimum_stock_transaction_gate', source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class TestTransactionGate(unittest.TestCase):
    def test_company_product_keys_sorted_and_deduplicated(self):
        scopes = [(2, 1, 3, 5), (1, 2, 4, 5), (2, 9, 3, 7), (1, 1, 3, 5)]
        self.assertEqual(module.gate_keys(scopes), ((1, 3), (1, 4), (2, 3)))

    def test_all_input_validated_before_first_write(self):
        for invalid in [(1, 2, True, 4), (1, 2, 3, 0), (1, 2, 3, 2**31), (1, 2, 3), [1, 2, 3, 4]]:
            with self.subTest(invalid=invalid):
                cr = Mock()
                with self.assertRaises(ValueError):
                    module.acquire_transaction_gates(cr, [(1, 2, 3, 4), invalid])
                self.assertEqual(cr.mock_calls, [])

    def test_empty_batch_rejected(self):
        cr = Mock()
        with self.assertRaises(ValueError):
            module.acquire_transaction_gates(cr, [])
        self.assertEqual(cr.mock_calls, [])

    def test_upsert_changes_fence_and_uses_bound_parameters(self):
        cr = Mock()
        keys = module.acquire_transaction_gates(cr, [(2, 1, 3, 4), (1, 1, 8, 4), (2, 2, 3, 4)])
        self.assertEqual(keys, ((1, 8), (2, 3)))
        self.assertEqual(len(cr.mock_calls), 2)
        for call, key in zip(cr.execute.call_args_list, keys):
            sql, params = call.args
            self.assertIn('ON CONFLICT (company_snapshot_id, product_snapshot_id)', sql)
            self.assertIn('DO UPDATE SET flip = NOT', sql)
            self.assertEqual(params, key)

    def test_database_error_propagates_without_retry_or_commit(self):
        cr = Mock()
        error = RuntimeError('simulated serialization failure')
        cr.execute.side_effect = error
        with self.assertRaises(RuntimeError) as raised:
            module.acquire_transaction_gates(cr, [(1, 2, 3, 4), (1, 2, 5, 4)])
        self.assertIs(raised.exception, error)
        self.assertEqual(len(cr.mock_calls), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
