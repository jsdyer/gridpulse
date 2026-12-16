import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import europe
import source_views


class MarketSources(unittest.TestCase):
    start = datetime(2026, 12, 8, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    date = "2026-12-08"

    def test_aeso_archive_keeps_older_days_and_replaces_only_rechecked_dates(self):
        market = source_views.ROOT / "web/market-data"
        capture = json.loads((market / "captures/aeso.json").read_text())
        archive = json.loads((market / "captures/aeso-history.json").read_text())
        self.assertEqual(capture["attribution"], source_views.AESO_CREDIT)
        self.assertEqual(archive, source_views.price_history(archive, capture))
        self.assertEqual(len(capture["tables"]), 2)
        self.assertEqual(len(capture["tables"][0]["rows"]), 7)
        self.assertIn("Alberta Electric System Operator (AESO)", (market / "index.html").read_text())
        self.assertIn("2026-12-04", [r[0] for r in archive["rows"]])
        self.assertEqual([r[:4] for r in archive["rows"][-7:]], capture["tables"][0]["rows"])
        before = archive["rows"]
        capture["checked"] = (datetime.fromisoformat(capture["checked"]) + timedelta(days=1)).isoformat()
        week = capture["tables"][0]["rows"]
        week.pop(0)
        week[-1][1:] = [2, 1, 4]
        week.append([(datetime.fromisoformat(week[-1][0])+timedelta(days=1)).date().isoformat(), 4, 2, 9])
        after = source_views.price_history(archive, capture)["rows"]
        self.assertEqual(after[:-7], before[:-6])
        self.assertEqual(after[-2][1:], [2, 1, 4, capture["checked"]])
        self.assertEqual(after[-1][1:], [4, 2, 9, capture["checked"]])
        for bad in ([5, 3, 4], [None, 0, 4], [False, 0, 4]):
            week[-1][1:] = bad
            with self.assertRaises(source_views.SourceError):
                source_views.price_history(archive, capture)
        week.pop()
        with self.assertRaises(source_views.SourceError):
            source_views.price_history(archive, capture)

    def test_aeso_single_request_preserves_dst_and_rejects_incomplete_hours(self):
        # Alberta's November 2025 clock change gives the last settlement day 25 hours.
        start = datetime(2025, 10, 27, 6, tzinfo=timezone.utc)
        now = datetime(2025, 11, 5, 16, tzinfo=timezone.utc)
        readings = [{"begin_datetime_utc": (start + timedelta(hours=i)).isoformat(), "pool_price": i}
                    for i in range(169)]
        with patch.object(source_views, "request", return_value={"return":{"Pool Price Report":readings}}) as fetch:
            days, hourly = source_views.pool_price({}, "fixture", now)
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(days["rows"][-1], ["2025-11-02", 156, 144, 168])
            self.assertEqual(len(hourly["rows"]), 25)
            readings[-1]["begin_datetime_utc"] = "2025-11-03T06:10:00Z"
            with self.assertRaises(source_views.SourceError):
                source_views.pool_price({}, "fixture", now)
            readings.pop()
            with self.assertRaises(source_views.SourceError):
                source_views.pool_price({}, "fixture", now)

    def test_coders_credit_follows_chart_and_capture(self):
        market = source_views.ROOT / "web/market-data"
        record = json.loads((market / "captures/coders.json").read_text())
        self.assertEqual(record["attribution"], source_views.CODERS_CREDIT)
        page = (market / "bc/index.html").read_text()
        for term in ("Hendriks", "2023", "CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/",
                     "https://cme-emh.ca/en/coders/", "highest hourly"):
            self.assertIn(term, page)
            self.assertIn(term, json.dumps(record["attribution"]))

    def test_daily_refresh_uses_dates_including_alberta_settlement_boundary(self):
        now = self.start + timedelta(hours=9)
        self.assertFalse(source_views.is_current("aeso", "2026-12-07T09:05:00+00:00", now, 1))
        self.assertFalse(source_views.is_current("aeso", "2026-12-08T02:30:00+00:00", now, 1))
        self.assertTrue(source_views.is_current("aeso", "2026-12-08T08:30:00+00:00", now, 1))
        self.assertFalse(source_views.is_current("gie", "2026-12-07T23:55:00+00:00", now, 1))
        self.assertTrue(source_views.is_current("coders", "2026-11-11T13:00:00+00:00", now, 90))

    def test_load_requires_complete_quarters_and_attribution(self):
        data = {"country": "nl", "endpoint": "public_power", "unit": "MW", "interval_minutes": 15,
                "license": "CC BY 4.0, attribution: energy-charts.info",
                "data": [{"timestamp": (self.start+timedelta(minutes=15*i)).isoformat(),
                          "values": {"load": 100+i}} for i in range(96)]}
        self.assertEqual(europe.load_days(data, "nl", self.start, self.end)[self.date][0], 101.5)
        data["data"].pop()
        self.assertFalse(europe.load_days(data, "nl", self.start, self.end))
        data["license"] = "review needed"
        with self.assertRaises(europe.SourceError):
            europe.load_days(data, "nl", self.start, self.end)

    def test_entsoe_repeats_only_explicit_step_curves_and_requires_forecast(self):
        payload = """<Doc><type>A65</type><process.processType>A01</process.processType>
        <TimeSeries><outBiddingZone_Domain.mRID>NL</outBiddingZone_Domain.mRID>
        <quantity_Measure_Unit.name>MAW</quantity_Measure_Unit.name><curveType>A03</curveType><Period>
        <timeInterval><start>2026-12-08T00:00Z</start><end>2026-12-09T00:00Z</end></timeInterval>
        <resolution>PT15M</resolution><Point><position>1</position><quantity>100</quantity></Point>
        <Point><position>2</position><quantity>200</quantity></Point></Period></TimeSeries></Doc>"""

        def parse(doc):
            return europe.hourly_days(europe.forecast_intervals(doc, "NL"), self.start, self.end)

        self.assertEqual(parse(payload)[self.date][0], 175)
        self.assertFalse(parse(payload.replace("A03", "A01")))
        with self.assertRaises(europe.SourceError):
            parse(payload.replace("A01", "A16"))
        with self.assertRaises(europe.SourceError):
            parse(payload.replace("NL", "FR"))

    def test_annual_gateway_timeout_retries_once_for_shorter_history(self):
        with patch.object(europe, "request", side_effect=europe.SourceError("HTTP 599")) as fetch:
            with self.assertRaisesRegex(europe.SourceError, "599"):
                europe.forecast_days("NL", "fixture", self.end - 365 * europe.DAY, self.end)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(fetch.call_args.kwargs["params"]["periodStart"],
                             (self.end - 90 * europe.DAY).strftime("%Y%m%d0000"))
        with patch.object(europe, "request", side_effect=europe.SourceError("HTTP 429")) as fetch:
            with self.assertRaisesRegex(europe.SourceError, "429"):
                europe.forecast_days("NL", "fixture", self.end - 365 * europe.DAY, self.end)
            self.assertEqual(fetch.call_count, 1)

    def test_utc_days_ignore_local_clock_change_and_exclude_only_bad_day(self):
        start = europe.timestamp("2026-10-25T02:00+02:00")
        samples = [(start + timedelta(hours=i), 60, 110) for i in range(48)]
        samples.append((start + timedelta(hours=23), 60, 150))
        self.assertEqual(europe.hourly_days(samples, start, start + timedelta(days=2)),
                         {"2026-10-26": [110]*24})

    def test_manifest_accepts_new_areas_and_keeps_previous_dates(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(europe, "CAPTURES", Path(folder)), \
             patch.object(europe, "AREAS", {"EX": {"name": "Example"}}):
            for day in ("2026-01-20", self.date):
                europe.store("load", "EX", {day: [120]*24}, self.date)
            self.assertEqual(europe.manifest()["load"]["EX"]["count"], 2)
            with self.assertRaises(europe.SourceError):
                europe.store("load", "EX", {}, self.date)
            self.assertEqual(len(json.loads(europe.filename("load", "EX").read_text())["days"]), 2)
