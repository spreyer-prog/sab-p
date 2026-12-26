"""Check one strict native aggregation probe, never count a known failure as passed."""
import argparse
import re
from pathlib import Path


TEST = 'TestSabNativeAggregationPending.test_pending_native_seven_to_three'
CROSS_PROJECT_TEST = 'TestSabCrossProjectAggregationPending.test_pending_cross_project_aggregation'
SUMMARY = re.compile(r'(\d+) failed,\s*(\d+) error\(s\) of (\d+) tests when loading database')
START = re.compile(r'\bStarting (\w+\.test_\w+)\s+\.\.\.')
KNOWN = re.compile(r'AssertionError:[^\n]*SAB_NATIVE_AGGREGATION: expected 3, observed 7\s*$', re.M)
CHECKPOINT = re.compile(r'^.*\bINFO\b[^\n]*SAB_NATIVE_AGGREGATION_E2E: receipt-return-recovery-bill verified\s*$', re.M)
CROSS_PROJECT_KNOWN = re.compile(r'AssertionError:[^\n]*SAB_CROSS_PROJECT_AGGREGATION: expected 1, observed 2\s*$', re.M)
CROSS_PROJECT_CHECKPOINT = re.compile(r'^.*\bINFO\b[^\n]*SAB_CROSS_PROJECT_AGGREGATION_E2E: two-project-receipt-topup verified\s*$', re.M)
MIXED_TEST = 'TestSabNativeAggregationPending.test_pending_native_mixed_project_stock'
MIXED_KNOWN = re.compile(r'AssertionError:[^\n]*SAB_MIXED_AGGREGATION: expected 1, observed 2\s*$', re.M)
MIXED_CHECKPOINT = re.compile(r'^.*\bINFO\b[^\n]*SAB_MIXED_AGGREGATION_E2E: project-stock-receipt-return verified\s*$', re.M)
CASES = {
    'mixed': (MIXED_TEST, MIXED_KNOWN, MIXED_CHECKPOINT, 'KNOWN_FAIL_MIXED_2_INSTEAD_OF_1'),
    'cabinet': (TEST, KNOWN, CHECKPOINT, 'KNOWN_FAIL_7_INSTEAD_OF_3'),
    'cross-project': (CROSS_PROJECT_TEST, CROSS_PROJECT_KNOWN, CROSS_PROJECT_CHECKPOINT, 'KNOWN_FAIL_2_INSTEAD_OF_1'),
}


def classify(log, exit_status, *, case='cabinet'):
    test, known_pattern, checkpoint_pattern, known_result = CASES[case]
    summaries = list(SUMMARY.finditer(log))
    if len(summaries) != 1:
        raise ValueError('Missing or ambiguous Odoo probe summary')
    summary = summaries[0]
    failed, errors, count = map(int, summary.groups())
    evidence = log[:summary.start()]
    if count != 1 or START.findall(evidence) != [test]:
        raise ValueError('Incomplete or unexpected aggregation probe execution')
    if errors or re.search(r'Test suite halted|Remaining tests will be skipped|\bSKIP(?:PED)?:\s*Test', log, re.I):
        raise ValueError('Aggregation probe errored, halted or skipped')
    checkpoints = list(checkpoint_pattern.finditer(evidence))
    if len(checkpoints) != 1 or checkpoints[0].start() < START.search(evidence).end():
        raise ValueError('Native aggregation lifecycle checkpoint missing or ambiguous')
    if failed == 0 and exit_status == 0 and not known_pattern.search(evidence):
        return 'PASS'
    known = list(known_pattern.finditer(evidence))
    if failed == 1 and exit_status != 0 and len(known) == 1 and known[0].start() > checkpoints[0].end():
        return known_result
    raise ValueError('Unexpected aggregation failure or inconsistent exit status')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('exit_status', type=int)
    parser.add_argument('--case', choices=CASES, default='cabinet')
    args = parser.parse_args()
    try:
        result = classify(args.log.read_text(encoding='utf-8', errors='replace'), args.exit_status, case=args.case)
    except (OSError, ValueError) as error:
        parser.exit(1, f'Aggregation probe rejected: {error}\n')
    print(f'Native aggregation diagnostic: {CASES[args.case][0]}: {result}')
    print('Separate diagnostic; KNOWN_FAIL is not a successful business invariant or a release.')


if __name__ == '__main__':
    main()
