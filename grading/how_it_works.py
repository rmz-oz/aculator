"""The Elif example for the "How aculator works" page (#56).

The numbers on the page are not typed in: they come from aculator_engine,
the same code that scores every student, run on the guidelines' example
(page 6). If the engine changes, the page and test_how_it_works change with it.

The guidelines link LOs to POs with weights 1.0 and 0.5; aculator uses a
1 to 5 level, and levels 2 and 1 give the same result (decision 0004).
"""

from decimal import ROUND_DOWN, Decimal

from aculator_engine import (
    calculate_course,
    combine_components,
    evaluate_po_report,
    po_display_scores,
    weighted_mean,
)

D = Decimal

GRADES = {"midterm": (D(90), D(100)), "project": (D(80), D(100))}
LO_WEIGHTS = [
    ("midterm", "LO1", D("0.6")),
    ("project", "LO1", D("0.4")),
    ("midterm", "LO2", D("0.4")),
    ("project", "LO2", D("1.0")),
]
LEVELS = [
    ("LO1", ("PO1", "a"), 2),
    ("LO2", ("PO1", "a"), 1),
    ("LO2", ("PO2", "a"), 2),
]
# The ECTS step: Elif's course and a second one that also feeds PO1.
ECTS = D(6)
SECOND_COURSE_ECTS = D(5)
SECOND_COURSE_PO1 = D(72)


def _whole(value):
    return value.quantize(D(1), rounding=ROUND_DOWN)


def elif_example(target):
    """The example's numbers; `target` is settings.PO_TARGET, so "met" is the app's own verdict."""
    lo, components, _, _ = calculate_course(GRADES, LO_WEIGHTS, LEVELS)
    po = po_display_scores(components)

    # Each grade's share of PO1: through each LO, by level, then by the
    # grade's weight inside that LO. The two contributions add up to PO1.
    lo_totals = {}
    for _, lo_id, weight in LO_WEIGHTS:
        lo_totals[lo_id] = lo_totals.get(lo_id, 0) + weight
    po1_levels = {lo_id: D(level) for lo_id, (code, _), level in LEVELS if code == "PO1"}
    level_total = sum(po1_levels.values())
    shares = dict.fromkeys(GRADES, D(0))
    for assessment, lo_id, weight in LO_WEIGHTS:
        if lo_id in po1_levels:
            shares[assessment] += po1_levels[lo_id] / level_total * weight / lo_totals[lo_id]
    contributions = {
        assessment: score / maximum * 100 * shares[assessment]
        for assessment, (score, maximum) in GRADES.items()
    }

    # The project brief rounds down at every step: LO2 82, then PO1 84.
    brief_lo2 = _whole(lo["LO2"])
    brief_po1 = _whole(weighted_mean(
        (_whole(lo[lo_id]) if lo_id != "LO2" else brief_lo2, level) for lo_id, level in po1_levels.items()
    ))
    report = evaluate_po_report([("PO1", [("a", "")]), ("PO2", [("a", "")])], components, target)

    po1_with_second_course = combine_components([
        ({("PO1", "a"): components[("PO1", "a")]}, ECTS),
        ({("PO1", "a"): SECOND_COURSE_PO1}, SECOND_COURSE_ECTS),
    ])[("PO1", "a")]

    return {
        "midterm": GRADES["midterm"][0],
        "project": GRADES["project"][0],
        "lo1": lo["LO1"],
        "lo2": lo["LO2"],
        "po1": po["PO1"],
        "po2": po["PO2"],
        "midterm_to_po1": contributions["midterm"],
        "project_to_po1": contributions["project"],
        "po1_met": report["PO1"]["met"],
        "po2_met": report["PO2"]["met"],
        "brief_lo2": brief_lo2,
        "brief_po1": brief_po1,
        "ects": ECTS,
        "second_ects": SECOND_COURSE_ECTS,
        "second_po1": SECOND_COURSE_PO1,
        "po1_two_courses": po1_with_second_course,
        # Weights as the page shows them: "midterm_LO1" and so on, and the levels.
        "w": {f"{assessment}_{lo_id}": weight for assessment, lo_id, weight in LO_WEIGHTS},
        "level": {f"{lo_id}_{code}": level for lo_id, (code, _), level in LEVELS},
        "lo1_total": lo_totals["LO1"],
        "lo2_total": lo_totals["LO2"],
        "po1_levels": level_total,
    }
