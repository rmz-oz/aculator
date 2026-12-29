"""Data for the figures that open a page: the head's map, the class spread."""

from django.urls import reverse

from aculator_engine import display

from .department import term_matrix
from .ring import outcome_names


def outcome_map(terms):
    """Courses, POs and the mean on every link between them, one entry per term, newest last."""
    entries, names = [], outcome_names()
    for term in terms:
        matrix = term_matrix(term)
        target = matrix["target"]
        entries.append({
            "term": str(term),
            "target": int(target),
            "courses": [
                {
                    "code": row["offering"].course.code, "name": row["offering"].course.name,
                    "url": reverse("course_report", args=[row["offering"].pk]),
                    "scores": [None if score is None else float(score) for score in row["scores"]],
                }
                for row in matrix["courses"]
            ],
            "outcomes": [
                {"code": po.code, "name": names.get(po.code, ""), "description": po.description, "mean": None if mean is None else float(mean)}
                for po, mean in zip(matrix["pos"], matrix["department_means"])
            ],
        })
    return entries


def class_spread(los, po_codes, rows, target, names):
    """Every student's shown score per outcome, for the class report's threshold line."""
    def column(cells):
        return [float(cell["value"]) for cell in cells if cell["state"] == "score"]

    groups = {
        "lo": [{"code": lo.code, "name": lo.description, "scores": column([row["lo_cells"][i] for row in rows])} for i, lo in enumerate(los)],
        "po": [{"code": code, "name": names.get(code, ""), "scores": column([row["po_cells"][i] for row in rows])} for i, code in enumerate(po_codes)],
    }
    if not any(outcome["scores"] for group in groups.values() for outcome in group):
        return None
    return {"target": int(display(target, "1")), **groups}
