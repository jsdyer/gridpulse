from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import generation_mix as gen


class GenerationMixTests(unittest.TestCase):
    def test_spain_uses_local_month_and_adds_solar_components_once(self):
        items = [
            {"id": key, "attributes": {"last-update": "2025-04-30T00:00:00+02:00",
                                        "values": [{"datetime": "2025-02-01T00:00:00+01:00",
                                                    "value": 100 if tech == "total" else 9}]}}
            for key, tech in gen.TECHNOLOGIES.items()
        ]
        month, dates = gen.spanish({"included": items}, 2025, "2025-03")
        self.assertEqual(month["2025-02"], {"total": 100, "wind": 9, "hydro": 9, "solar": 18})
        self.assertEqual(dates["hydro"], "2025-04-30")
        with self.assertRaises(ValueError):
            gen.spanish({"included": items + items[:1]}, 2025, "2025-03")
        with self.assertRaises(ValueError):
            gen.spanish({"included": items}, 2025, "2025-02")

    def test_brazil_total_excludes_subsystems_demand_and_exchange(self):
        start = datetime(2024, 2, 1)
        head = "id_subsistema;din_instante;val_gerhidraulica;val_gertermica;val_gereolica;val_gersolar;val_carga;val_intercambio"
        rows = [head, "NE;2024-02-01 00:00:00;23;9;7;5;0;0"]
        rows.extend(f"SIN;{start + timedelta(hours=i)};1;2;3;4;100;150" for i in range(29 * 24))
        period = gen.brazilian("\n".join(rows), 2024, "2024-03")
        self.assertEqual(period["2024-02"]["total"], 29 * 24 * 10)
        self.assertEqual(period["2024-02"]["solar"], 29 * 24 * 4)
        for bad in [rows[:-1], rows + [rows[-1]]]:
            with self.assertRaises(ValueError):
                gen.brazilian("\n".join(bad), 2024, "2024-03")

    def test_danish_clock_change_and_two_price_areas(self):
        zone = ZoneInfo("Europe/Copenhagen")
        headers = [*gen.BASE_DK, "CommercialPowerMWh", "UnknownProdMWh"]
        rows = ["HourUTC;HourDK;PriceArea;LocalPowerSelfConMWh;ExchangeNO_MWh;" + ";".join(headers)]
        # October 2025 includes a repeated 02:00. Keep both real hours.
        for j in range(745):
            utc = datetime(2025, 9, 30, 22, tzinfo=gen.timezone.utc) + timedelta(hours=j)
            for area in ["DK1", "DK2"]:
                local = utc.astimezone(zone).replace(tzinfo=None)
                rows.append(f"{utc.replace(tzinfo=None)};{local};{area};99;500;" + ";".join(["1,5"] * len(headers)))
        oct25 = gen.danish("\n".join(rows), 2025, "2025-11")["2025-10"]
        self.assertEqual(oct25["total"], 745 * 2 * 1.5 * len(headers))
        self.assertEqual(oct25["wind"], 745 * 2 * 1.5 * 4)
        self.assertEqual(oct25["solar"], 745 * 2 * 1.5 * 4)
        self.assertEqual(oct25["offshore"], 745 * 2 * 1.5 * 2)
        self.assertEqual(oct25["onshore"], 745 * 2 * 1.5 * 2)
        # Only the first sea and last land columns produce anything.
        mixed = [rows[0]]
        values = ["2" if k == "OffshoreWindLt100MW_MWh" else
                  "3" if k == "OnshoreWindGe50kW_MWh" else "0" for k in headers]
        for row in rows[1:]:
            mixed.append(row.partition("500;")[0] + "500;" + ";".join(values))
        result = gen.danish("\n".join(mixed), 2025, "2025-11")["2025-10"]
        self.assertEqual(result["offshore"], 745 * 2 * 2)
        self.assertEqual(result["onshore"], 745 * 2 * 3)
        self.assertEqual(result["wind"], result["total"])
        for bad in (rows[:-1], rows + rows[-1:]):
            with self.assertRaises(ValueError):
                gen.danish("\n".join(bad), 2025, "2025-11")

    def test_germany_preserves_local_month_and_sums_components(self):
        def data(url):
            value = 3 if "/4067/" in url else 2 if "/1225/" in url else 1
            return json.dumps({"series": [[1735686000000, value], [1738364400000, None]]})
        months, urls = gen.german(data, 2025, "2025-03")
        self.assertNotIn("nuclear", urls)
        self.assertEqual(months, {"2025-01": {"total": 14, "solar": 1, "hydro": 1,
                                              "wind": 5, "onshore": 3, "offshore": 2}})
        with self.assertRaises(ValueError):
            gen.german(lambda _: '{"series":[[1735686000000,null]]}', 2025, "2025-03")

    def test_complete_wind_components_only(self):
        self.assertNotIn("offshore", gen.month(total=10, wind=5))
        self.assertEqual(gen.month(total=10, wind=5, onshore=4, offshore=0.999)["wind"], 5)
        for pair in [(1, None), (None, 1), (1, 2), (6, -1), (4, float("nan"))]:
            with self.assertRaises(ValueError):
                gen.month(total=10, wind=5, onshore=pair[0], offshore=pair[1])

    def test_saved_data_preserves_all_canadian_regions_and_consistent_status(self):
        doc = json.loads(gen.OUT.read_text())
        status = json.loads((gen.OUT.parent / 'status.json').read_text())
        places = doc["places"]
        self.assertEqual(set(places), {*gen.NATIONAL, *gen.REGIONS})
        shared = set.intersection(*(set(places[k]["months"]) for k in gen.NATIONAL))
        self.assertGreater(len(shared), 100)
        self.assertIsNone(places["dk"]["months"]["2013-12"]["solar"])
        self.assertIn("nuclear", places["de"]["editions"]["2023"]["inputs"])
        self.assertEqual(max(shared), status["latest_shared_month"])
        self.assertEqual(len(shared), status["measurements"])
        self.assertEqual(doc["checked_at"], status["checked_at"])
        self.assertLess(max(shared), doc["checked_at"][:7])
        for code, place in places.items():
            for item in place["months"].values():
                self.assertEqual(gen.month(**item), item)
                if code in {"dk", "de"}:
                    self.assertAlmostEqual(item["wind"], item["offshore"] + item["onshore"], delta=0.001001)
                else:
                    self.assertNotIn("offshore", item)
