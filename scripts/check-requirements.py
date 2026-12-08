"""Check every source requirement has honest, file-grounded current traceability."""
import csv
import pathlib
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / 'docs/requirements'
with (DIRECTORY / 'baseline.csv').open(newline='') as source:
    baseline = list(csv.DictReader(source))
with (DIRECTORY / 'traceability.csv').open(newline='') as source:
    traceability = list(csv.DictReader(source))
expected = {row['requirement_id']: row for row in baseline}
actual = {row['requirement_id']: row for row in traceability}
assert len(expected) == len(baseline) == 50, 'Baseline must retain the supplied 50 unique requirements.'
assert len(actual) == len(traceability) == 50 and actual.keys() == expected.keys(), 'Every source requirement needs exactly one current status.'
for identifier, row in actual.items():
    for field in ('title', 'origin', 'source_id', 'source_locator'):
        assert row[field] == expected[identifier][field], identifier + ': source metadata changed: ' + field
    for field in ('status', 'implementation', 'acceptance_evidence', 'remaining_dependency'):
        assert row[field].strip(), identifier + ': missing ' + field
    for field in ('implementation', 'acceptance_evidence'):
        for path in row[field].split(';'):
            assert (ROOT / path.strip()).exists(), identifier + ': missing evidence path: ' + path
print('All 50 source requirements retain their metadata and have status, existing implementation/evidence paths and dependencies.')
print(dict(Counter(row['status'].split(' · ')[0] for row in traceability)))
