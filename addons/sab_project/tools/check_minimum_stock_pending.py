"""Classify a separate opt-in Odoo probe; never count a known failure as passed."""
import argparse
import re
from pathlib import Path


PROBES = {
    "test_pending_shared_topup_batch": "BATCH",
    "test_pending_shared_topup_sequential_rfq": "SEQUENTIAL",
}
CLASS = "TestSabSharedMinimumStockPending"
SUMMARY = re.compile(r"(\d+) failed,\s*(\d+) error\(s\) of (\d+) tests when loading database")
START = re.compile(r"\bStarting (\w+\.test_\w+)\s+\.\.\.")
# Only an actual assertion failure with the known erroneous quantity is
# classified as the open defect. Fixture errors, skipped tests, another
# quantity, and unrelated failures are not accepted as that diagnosis.
KNOWN = re.compile(r"AssertionError:[^\n]*SAB_SHARED_TOPUP_(BATCH|SEQUENTIAL): expected 15, observed 20(?:\.0+)?\s*$", re.M)


def classify(log, exit_status):
    summaries = list(SUMMARY.finditer(log))
    if len(summaries) != 1:
        raise ValueError("Missing or ambiguous Odoo probe summary")
    summary = summaries[0]
    failed, errors, count = map(int, summary.groups())
    started = START.findall(log[:summary.start()])
    expected = {f"{CLASS}.{method}" for method in PROBES}
    if count != len(expected) or len(started) != len(expected) or set(started) != expected:
        raise ValueError("Incomplete or unexpected Odoo probe execution")
    if errors or re.search(r"Test suite halted|Remaining tests will be skipped|\bSKIP(?:PED)?:\s*Test", log, re.I):
        raise ValueError("Odoo probe errored, halted or skipped")
    known = set(KNOWN.findall(log[:summary.start()]))
    if failed != len(known) or (failed == 0) != (exit_status == 0):
        raise ValueError("Unexpected probe failures or inconsistent exit status")
    return {name: ("KNOWN_FAIL_20_INSTEAD_OF_15" if label in known else "PASS")
            for name, label in PROBES.items()}


def require_pass(result):
    if set(result) != set(PROBES) or any(state != "PASS" for state in result.values()):
        raise ValueError("Previously passing minimum-stock invariants regressed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("exit_status", type=int)
    parser.add_argument("--require-pass", action="store_true", help="Reject any previously fixed defect")
    args = parser.parse_args()
    try:
        result = classify(args.log.read_text(encoding="utf-8", errors="replace"), args.exit_status)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Minimum-stock probe rejected: {error}\n")
    for name, state in result.items():
        print(f"Minimum-stock diagnostic: {name}: {state}")
    if args.require_pass:
        try:
            require_pass(result)
        except ValueError as error:
            parser.exit(1, f"Minimum-stock regression gate rejected: {error}\n")
    print("Separate diagnostic only; KNOWN_FAIL is not a successful business invariant or a release.")


if __name__ == "__main__":
    main()
