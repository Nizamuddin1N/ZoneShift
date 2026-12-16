import unittest
import numpy as np
import pandas as pd

from zoneshift.analysis import estimate_did, prepare_panel


class DifferenceInDifferencesTests(unittest.TestCase):
    def test_recovers_injected_decline(self):
        rng = np.random.default_rng(7)
        days = pd.date_range("2024-01-01", "2025-04-30", freq="D")
        rows = []
        for z in range(10):
            treated = z < 5
            for day in days:
                lam = 50 * (0.8 if treated and day >= pd.Timestamp("2025-02-01") else 1)
                n = rng.poisson(lam)
                rows.append((z, day, n, 25., 4., 2., 10.))
        mart = pd.DataFrame(rows, columns=["zone_id", "trip_date", "trips", "avg_fare", "avg_tip", "avg_distance", "avg_speed_mph"])
        panel = prepare_panel(mart, list(range(5)))
        result = estimate_did(panel)
        self.assertLess(result["percent_change"], -10)
        self.assertGreater(result["percent_change"], -30)


if __name__ == "__main__": unittest.main()
