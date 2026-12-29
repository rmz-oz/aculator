from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal(0)
ONE = Decimal(1)
HUNDRED = Decimal(100)


def weighted_mean(pairs):
    """Return the weighted mean, or None if the total weight is zero."""
    numerator = ZERO
    denominator = ZERO
    for value, weight in pairs:
        numerator += value * weight
        denominator += weight

    if denominator == ZERO:
        return None
    return numerator / denominator


def display(value, places="0.1"):
    """Round a score for display and preserve missing scores."""
    if value is None:
        return None
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def grouped_means(groups):
    """Return group means for groups with a nonzero total weight."""
    results = {}
    for key, pairs in groups.items():
        score = weighted_mean(pairs)
        if score is not None:
            results[key] = score
    return results


def calculate_course(grades, lo_weights, component_weights, question_scores=None):
    """Return LO scores, component scores, LO counts, and PO counts.

    grades maps assessment IDs to (score, max_score). max_score must be
    positive. An absence that counts is a score of 0; leave out grades that
    do not count (missing, or replaced by a makeup).
    lo_weights contains (assessment_id, lo_id, weight) rows.
    component_weights contains (lo_id, (po_code, component_code), level) rows.
    question_scores maps (assessment_id, lo_id) to the percentage the questions
    give that LO; without one the LO takes the percentage of the whole assessment.
    """
    question_scores = question_scores or {}
    percentages = {
        assessment_id: score / max_score * HUNDRED
        for assessment_id, (score, max_score) in grades.items()
    }

    per_lo = defaultdict(list)
    lo_assessment_ids = defaultdict(set)
    for assessment_id, lo_id, weight in lo_weights:
        if assessment_id in percentages and weight > ZERO:
            score = question_scores.get((assessment_id, lo_id), percentages[assessment_id])
            per_lo[lo_id].append((score, weight))
            lo_assessment_ids[lo_id].add(assessment_id)

    lo_scores = grouped_means(per_lo)

    per_component = defaultdict(list)
    po_assessment_ids = defaultdict(set)
    for lo_id, key, level in component_weights:
        if lo_id in lo_scores:
            per_component[key].append((lo_scores[lo_id], Decimal(level)))
            po_code, _ = key
            po_assessment_ids[po_code].update(lo_assessment_ids[lo_id])

    return (
        lo_scores,
        grouped_means(per_component),
        {lo_id: len(ids) for lo_id, ids in lo_assessment_ids.items()},
        {po_code: len(ids) for po_code, ids in po_assessment_ids.items()},
    )


def combine_components(weighted_courses):
    """Combine matching components from (component_scores, weight) pairs."""
    groups = defaultdict(list)
    for component_scores, weight in weighted_courses:
        for key, score in component_scores.items():
            groups[key].append((score, weight))
    return grouped_means(groups)


def po_display_scores(component_scores):
    """Return the equal-weight mean of the available components of each PO."""
    groups = defaultdict(list)
    for (po_code, _), score in component_scores.items():
        groups[po_code].append((score, ONE))
    return grouped_means(groups)


def evaluate_po_report(definitions, component_scores, threshold):
    """Evaluate each PO against its defined components and the raw threshold.

    definitions contains (po_code, [(component_code, description), ...]) rows.
    A component without a score has status "no evidence" and keeps its PO
    from being met; a PO without defined components is not met.
    """
    threshold = Decimal(str(threshold))
    if not threshold.is_finite() or not ZERO <= threshold <= HUNDRED:
        raise ValueError("Threshold must be between 0 and 100.")

    report = {}
    for po_code, defined_components in definitions:
        components = {}
        available = []
        for component_code, description in defined_components:
            score = component_scores.get((po_code, component_code))
            met = score is not None and score >= threshold

            if score is None:
                status = "no evidence"
            elif met:
                status = "met"
            else:
                status = "not met"

            components[component_code] = {
                "description": description,
                "score": score,
                "status": status,
                "met": met,
            }
            if score is not None:
                available.append((score, ONE))

        report[po_code] = {
            "score": weighted_mean(available),
            "met": bool(components) and all(item["met"] for item in components.values()),
            "components": components,
        }
    return report
