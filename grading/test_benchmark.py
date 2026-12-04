"""The load test's on-demand mode (#50) computes what the precomputed one reads.

benchmark_server.py swaps department_po_scores for a version that recomputes
every grade on each request. If the two drift apart, the benchmark measures
something the app does not do, so they are compared here.
"""

import io
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase

from benchmark_server import department_scores_on_demand

from .materialized_views import refresh_materialized_views
from .services import department_po_scores


class OnDemandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("fake_data", students=12, years=2, stdout=io.StringIO())

    def test_same_department_means_as_the_view(self):
        refresh_materialized_views()
        for min_students in (1, 5):
            precomputed = department_po_scores(min_students=min_students)
            on_demand = department_scores_on_demand(min_students=min_students)
            self.assertTrue(precomputed)
            self.assertEqual(set(precomputed), set(on_demand))
            for code, score in precomputed.items():
                self.assertAlmostEqual(Decimal(score), Decimal(on_demand[code]), delta=Decimal("1e-6"), msg=code)
