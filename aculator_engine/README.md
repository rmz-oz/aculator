# Aculator Engine

A Python 3.12+ package for learning outcome (LO) scores, program outcome
(PO) component scores, and counts of distinct assessments used as evidence.
It has no runtime dependencies.

## Installation

From the repository root, run `python -m pip install .`.

## Elif example

```python
from decimal import Decimal as D

from aculator_engine import calculate_course, display, po_display_scores

los, components, lo_counts, po_counts = calculate_course(
    {"midterm": (D("90"), D("100")), "project": (D("80"), D("100"))},
    [
        ("midterm", "LO1", D("0.6")),
        ("project", "LO1", D("0.4")),
        ("midterm", "LO2", D("0.4")),
        ("project", "LO2", D("1.0")),
    ],
    [("LO1", ("PO1", "a"), 2), ("LO2", ("PO1", "a"), 1), ("LO2", ("PO2", "a"), 1)],
)

print(display(po_display_scores(components)["PO1"]))  # 85.0
```

Supply grades as `(score, max_score)` pairs of decimals with a positive maximum.
Omit missing grades and supply a zero score for an absence that counts.
With `question_scores={("midterm", "LO1"): D("85")}` an LO takes the score its own
questions give it instead of the whole assessment's percentage.
Resolve makeup grades before calling `calculate_course`. Choose the course
attempts that count before calling `combine_components` with ECTS weights.
Use `evaluate_po_report` for threshold checks on unrounded scores and
`display` to round for presentation.

The Aculator app also computes the same scores in SQL (`refresh_scores()`,
migrations 0014 and 0026) for its reports. `grading/test_score_tables.py` keeps the two
equal; change both together.

## Tests

From the repository root:

```sh
python -m pip install '.[test]'
python -m unittest -v aculator_engine.tests.test_engine
```
