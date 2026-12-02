import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from atlantic_power import ns_hourly, pei_rows, BALANCE_COLUMNS, PROVINCES


class AtlanticTests(unittest.TestCase):
    def test_missing_values_stay_distinct_from_zero(self):
        raw=b'HOUR,Date/time,Load [MW]\n1,2026-01-01 01:00,0\n2,2026-01-01 02:00,\n3,2026-01-01 03:00,Data Lost Due To Cybersecurity Incident \n24,2026-01-01 00:00,500.25\n'
        self.assertEqual(ns_hourly(raw), [('2026-01-01 HE 01',[0]),('2026-01-01 HE 24',[500.25])])
        raw=b'updatetime,on-island-load,on-island-wind,on-island-solar,on-island-fossil\n2026-04-01 01:00:00,9,3,4,2\n2026-05-02 01:00:00,300,0,-0.1,\n2026-05-02 01:15:00,310,,1,0\n'
        self.assertEqual(pei_rows(raw), [['2026-05-02T01:00:00',[300,0,-0.1,None]],['2026-05-02T01:15:00',[310,None,1,0]]])

    def test_balance_flags_and_complete_downloads(self):
        snap=json.loads((ROOT/'web/data/atlantic/balance.json').read_text())
        for p in PROVINCES:
            history=snap['history'][p]
            self.assertEqual(min(history),'2008-01')
            self.assertGreater(len(history),200)
            self.assertTrue(all(set(components)==set(BALANCE_COLUMNS) for components in history.values()))
            self.assertTrue(all(value is None or isinstance(value,int) for components in history.values() for value,flag in components.values()))
