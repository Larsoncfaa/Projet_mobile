"""Small deterministic fixtures verify calculations, never feed the dashboard."""
import json
import unittest
from datetime import date
from pathlib import Path

import pandas as pd
import data_access as db
import visuals


class BusinessTests(unittest.TestCase):
    def test_weighted_means(self):
        self.assertAlmostEqual(db.weighted_mean(pd.Series([10., 20., None]), pd.Series([9, 1, 100])), 11)
        self.assertIsNone(db.weighted_mean(pd.Series([None]), pd.Series([2])))

    def test_scope_inclusive_and_dimensions(self):
        data = pd.DataFrame({"hour": pd.to_datetime(["2025-03-01 23:00", "2025-03-02 00:00", "2025-03-03 00:00"]), "zone_id": [1, 1, 2]})
        self.assertEqual(len(db.select_rows(data, date(2025, 3, 1), date(2025, 3, 1))), 1)
        self.assertEqual(len(db.select_rows(data, zone_ids=[1], weekdays=[6], hours=(0, 0))), 1)
        self.assertTrue(db.select_rows(data, zone_ids=[]).empty)

    def test_quality_ratio_and_whole_month_scope(self):
        data = pd.DataFrame({"source_month": pd.to_datetime(["2025-01-01", "2025-02-01"]),
            "rows_received": [100, 900], "rows_rejected": [20, 9], "rows_accepted": [80, 891]})
        self.assertAlmostEqual(db.quality_totals(data)["rejection_pct"], 2.9)
        self.assertEqual(len(db.quality_scope(data, date(2025, 2, 15), date(2025, 2, 16))), 1)

    def test_schema_and_zero_baseline(self):
        with self.assertRaises(ValueError): db.schema_name('blue; DROP TABLE mobility.zones')
        self.assertIsNone(db.improvement(0, 2))
        self.assertEqual(db.improvement(10, 8), 20)

    def test_certified_tip_aggregates_or_fallback(self):
        history = pd.DataFrame({"hour": pd.to_datetime(["2025-03-01", "2025-03-02"]),
            "zone_id": [1, 1], "trip_count": [9, 1], "avg_tip_amount": [2., 4.]})
        quality = pd.DataFrame({"source_month": pd.to_datetime(["2025-03-01"]), "rows_accepted": [10]})
        self.assertIsNone(db.tips_from_complete_aggregates(history, history, quality, set()))
        result = db.tips_from_complete_aggregates(history, history, quality, {"2025-03"})
        self.assertAlmostEqual(result.tip_sum.sum() / result.tip_n.sum(), 2.2)
        quality["rows_accepted"] = 11
        self.assertIsNone(db.tips_from_complete_aggregates(history, history, quality, {"2025-03"}))

    def test_genuine_geometry_and_coverage(self):
        geo = visuals.load_geometry()
        ids = {int(f["properties"]["locationid"]) for f in geo["features"]}
        self.assertEqual(len(geo["features"]), 263)
        self.assertEqual(len(ids), 260)
        self.assertEqual(set(range(1, 266)) - ids, {57, 104, 105, 264, 265})
        def coordinates(value):
            if isinstance(value[0], (int, float)):
                self.assertTrue(-75 < value[0] < -73 and 40 < value[1] < 42)
            else:
                for part in value: coordinates(part)
        for feature in geo["features"]: coordinates(feature["geometry"]["coordinates"])

    def test_tip_denominator_and_no_duplicate_map_totals(self):
        data = pd.DataFrame({"zone_id": [1], "trip_count": [10], "avg_fare_amount": [20.], "avg_duration_min": [12.]})
        zones = pd.DataFrame({"zone_id": [1], "zone_name": ["Newark Airport"], "borough": ["EWR"]})
        result = db.zone_summary(data, zones, pd.DataFrame({"zone_id": [1], "tip_sum": [8.], "tip_n": [2]}))
        self.assertEqual(result.tip.iloc[0], 4.)
        deck, count = visuals.map_deck(result)
        self.assertEqual(count, 1)
        self.assertEqual(len(json.loads(deck.to_json())["layers"][0]["data"]["features"]), 263)


if __name__ == "__main__": unittest.main(verbosity=2)
