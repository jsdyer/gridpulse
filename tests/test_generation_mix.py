from datetime import datetime, timedelta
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

    def test_saved_data_preserves_all_canadian_regions_and_consistent_status(self):
        doc = json.loads(gen.OUT.read_text())
        status = json.loads((gen.OUT.parent / 'status.json').read_text())
        places = doc["places"]
        self.assertEqual(set(places), {"ca", "es", "br", *gen.REGIONS})
        shared = set.intersection(*(set(places[k]["months"]) for k in ("ca", "es", "br")))
        self.assertGreater(len(shared), 100)
        self.assertEqual(max(shared), status["latest_shared_month"])
        self.assertEqual(len(shared), status["measurements"])
        self.assertEqual(doc["checked_at"], status["checked_at"])
        self.assertLess(max(shared), doc["checked_at"][:7])
        for place in places.values():
            for item in place["months"].values():
                self.assertEqual(gen.month(**item), item)
