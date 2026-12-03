from decimal import Decimal
from fractions import Fraction
from unittest import TestCase

from hypothesis import example, given
from hypothesis import strategies as st

from aculator_engine import calculate_course, display, po_display_scores, weighted_mean


class ElifExampleTests(TestCase):
    def test_guidelines_example(self):
        los, components, lo_counts, po_counts = calculate_course(
            {"midterm": (Decimal(90), Decimal(100)), "project": (Decimal(80), Decimal(100))},
            [
                ("midterm", "LO1", Decimal("0.6")),
                ("project", "LO1", Decimal("0.4")),
                ("midterm", "LO2", Decimal("0.4")),
                ("project", "LO2", Decimal("1.0")),
            ],
            [("LO1", ("PO1", "a"), 2), ("LO2", ("PO1", "a"), 1), ("LO2", ("PO2", "a"), 1)],
        )
        self.assertEqual(los["LO1"], Decimal(86))
        self.assertEqual(los["LO2"], Decimal(116) / Decimal("1.4"))
        self.assertEqual(display(po_display_scores(components)["PO1"]), Decimal("85.0"))
        self.assertEqual(lo_counts, {"LO1": 2, "LO2": 2})
        self.assertEqual(po_counts, {"PO1": 2, "PO2": 2})


GRADES = st.decimals(min_value=0, max_value=100, places=2)
WEIGHTS = st.decimals(min_value=0, max_value=1, places=4)
POSITIVE_WEIGHTS = st.decimals(min_value="0.0001", max_value=1, places=4)


@st.composite
def weighted_pairs(draw):
    pairs = draw(st.lists(st.tuples(GRADES, WEIGHTS), max_size=29))
    index = draw(st.integers(min_value=0, max_value=len(pairs)))
    pairs.insert(index, (draw(GRADES), draw(POSITIVE_WEIGHTS)))
    return pairs


class WeightedMeanPropertyTests(TestCase):
    @given(weighted_pairs())
    @example([(Decimal(0), Decimal(1))])
    @example([(Decimal(100), Decimal(1))])
    def test_score_is_between_zero_and_one_hundred(self, pairs):
        score = weighted_mean(pairs)

        self.assertIsNotNone(score)
        self.assertLessEqual(Decimal(0), score)
        self.assertLessEqual(score, Decimal(100))

    @given(weighted_pairs())
    def test_score_matches_sum_of_reference_contributions(self, pairs):
        total_weight = sum(Fraction(weight) for _, weight in pairs)
        total = sum(Fraction(grade) * Fraction(weight) / total_weight for grade, weight in pairs)
        expected = Decimal(total.numerator) / Decimal(total.denominator)

        self.assertAlmostEqual(weighted_mean(pairs), expected, places=6)

    @given(
        weighted_pairs(),
        st.decimals(min_value="0.01", max_value=100, places=2),
    )
    def test_scaling_all_weights_preserves_score(self, pairs, factor):
        scaled_pairs = [(grade, weight * factor) for grade, weight in pairs]

        self.assertAlmostEqual(weighted_mean(scaled_pairs), weighted_mean(pairs), places=6)

    @given(st.lists(GRADES, max_size=30))
    @example([])
    def test_zero_total_weight_returns_none(self, grades):
        pairs = [(grade, Decimal(0)) for grade in grades]

        self.assertIsNone(weighted_mean(pairs))
