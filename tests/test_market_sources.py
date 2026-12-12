import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import source_views as views


class MarketSources(unittest.TestCase):
    def test_adjusted_load_requires_all_96_quarters_and_the_attribution(self):
        start = datetime(2026, 12, 8, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        data = {"country": "nl", "unit": "MW", "interval_minutes": 15,
                "license": "CC BY 4.0, attribution: energy-charts.info",
                "data": [{"timestamp": (start+timedelta(minutes=15*i)).isoformat(), "values": {"load": 100+i}}
                         for i in range(96)]}
        with patch.object(views, "request", return_value=data):
            table, = views.energy_charts_load(start, end)
            self.assertEqual(table["rows"][0], ["00:00", 101.5])
            self.assertIn("adjusted", table["title"])
            data["data"].pop()
            with self.assertRaisesRegex(views.SourceError, "incomplete"):
                views.energy_charts_load(start, end)

    def test_entsoe_repeats_only_an_explicit_step_curve(self):
        start = datetime(2026, 12, 8, tzinfo=timezone.utc)
        payload = """<Doc><TimeSeries><outBiddingZone_Domain.mRID>NL</outBiddingZone_Domain.mRID>
        <quantity_Measure_Unit.name>MAW</quantity_Measure_Unit.name><curveType>A03</curveType><Period>
        <timeInterval><start>2026-12-08T00:00Z</start><end>2026-12-09T00:00Z</end></timeInterval>
        <resolution>PT15M</resolution><Point><position>1</position><quantity>100</quantity></Point>
        <Point><position>2</position><quantity>200</quantity></Point></Period></TimeSeries></Doc>"""
        with patch.object(views, "request", return_value=payload.encode()):
            table, = views.european_load({"nl_zone":"NL"}, "fixture", start+timedelta(days=3))
            self.assertEqual(table["rows"][0][1], 175)
        with patch.object(views, "request", return_value=payload.replace("A03", "A01").encode()):
            with self.assertRaisesRegex(views.SourceError, "missing"):
                views.european_load({"nl_zone":"NL"}, "fixture", start+timedelta(days=3))
