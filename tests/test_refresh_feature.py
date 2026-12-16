import csv
import io
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import producers
import refresh_feature


class GenerationRefreshTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.folder = self.root / "web/monthly-generation"
        self.folder.mkdir(parents=True)
        (self.root / "scripts").mkdir()
        for name in ("feature.json", "scripts/feature.html"):
            shutil.copyfile(ROOT / name, self.root / name)
        source = patch.dict(os.environ, COOLCODE_SOURCE_CACHE=str(self.root))
        source.start()
        self.addCleanup(source.stop)
        self.rows = [
            [producers.CLASSES[0], kind, region, f"2025-{month:02}", "Megawatt hours", "units", value, ""]
            for region in producers.PLACES.values()
            for month in range(1, 13)
            for kind, value in [(producers.TOTAL, "100"), ("Hydraulic turbine", "0")]
        ]

    def write_source(self, rows):
        content = io.StringIO()
        writer = csv.writer(content)
        writer.writerow(["Class of electricity producer", "Type of electricity generation", "GEO",
                         "REF_DATE", "UOM", "SCALAR_FACTOR", "VALUE", "STATUS"])
        writer.writerows(rows)
        with ZipFile(self.root / "grid.zip", "w") as archive:
            archive.writestr("25100015.csv", content.getvalue())

    def test_late_producer_failure_preserves_all_previous_files(self):
        self.write_source(self.rows)
        refresh_feature.run(self.root)
        path = self.folder / "producers.json"
        doc = json.loads(path.read_text())
        doc["history"]["ca"]["2024-12"] = doc["history"]["ca"]["2025-01"]
        path.write_text(json.dumps(doc))
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        self.rows[1][6] = "12"
        self.write_source(self.rows)
        with self.assertRaisesRegex(ValueError, "drop saved months"):
            refresh_feature.run(self.root)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.folder.iterdir()})

    def test_duplicate_and_lost_generation_rows_but_allow_withdrawal(self):
        self.write_source(self.rows)
        refresh_feature.run(self.root)
        path = self.folder / "records.json"
        before = path.read_bytes()
        self.assertIn(["Hydraulic turbine", "Canada", "2025-01", 0, "", 0], json.loads(before)["rows"])
        for rows, error in [(self.rows + [self.rows[1]], "Duplicate"), (self.rows[:1] + self.rows[2:], "Missing")]:
            self.write_source(rows)
            with self.assertRaisesRegex(ValueError, error):
                refresh_feature.run(self.root)
            self.assertEqual(before, path.read_bytes())
        self.rows[1][6:] = ["", ".."]
        self.write_source(self.rows)
        refresh_feature.run(self.root)
        self.assertEqual(len(json.loads(path.read_text())["rows"]), len(self.rows) - 1)
