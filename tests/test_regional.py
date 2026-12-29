from pathlib import Path
import hashlib,json,sys,unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import regional
from regional_pages import supply,operator
from atlantic_power import REGIONS,TERRITORIES

class RegionalTests(unittest.TestCase):
    def test_all_regions_and_territorial_omissions(self):
        balance=json.loads((ROOT/'web/data/atlantic/balance.json').read_text())
        self.assertEqual(set(balance['history']),set(REGIONS))
        for key in REGIONS:
            data=supply(balance,key)
            self.assertEqual(len(data['columns']),2 if key in TERRITORIES else 4)
            self.assertGreater(len(data['rows']),200)
            self.assertEqual(data['rows'][0][0],'2008-01')

    def test_ontario_uses_provincial_column_and_preserves_hour_24(self):
        raw=b'header\nDate,Hour,Market Demand,Ontario Demand\n2026-01-01,24,222,180\n'
        self.assertEqual(regional.ontario(raw,2026),[['2026-01-01 HE 24',[180]]])
        with self.assertRaises(ValueError):regional.ontario(raw,2025)

    def test_nb_signs_gaps_and_repeated_clock(self):
        raw=b'HOUR,NB_LOAD,NB_DEMAND,ISO_NE,NMISA,QUEBEC,NOVA_SCOTIA,PEI\n'
        raw+=b'2026-11-01 01:00,100,103,-10,1,NA,0,22\n2026-11-01 01:00,99,101,1,2,3,4,-5\n'
        rows=regional.new_brunswick(raw,'2026-11')
        self.assertEqual(rows[0],['2026-11-01T01:00-03:00',[103,100,22,0,None,-10,1]])
        self.assertEqual(rows[1][0],'2026-11-01T01:00-04:00')
        regional.check('nb',rows)
        with self.assertRaises(ValueError):regional.check('nb',rows[::-1])

    def test_quebec_ambiguous_hours_are_not_assigned(self):
        raw=b'date;moyenne_mw\n2025-11-02T06:00Z;100\n2025-11-02T06:00Z;101\n2025-11-02T07:00Z;99.4\n'
        self.assertEqual(regional.quebec(raw),[['2025-11-02T02:00-05:00',[99.4]]])

    def test_alberta_annual_totals_and_scope(self):
        data=operator(ROOT/'web/data/regional','ab')
        self.assertIn("Alberta Electric System Operator (AESO)", data["csv_credit"])
        self.assertIn(data["source"], data["csv_credit"])
        self.assertEqual(len(data['rows']),8760)
        self.assertEqual(data['rows'][0],['2025-01-01T00:00',[10236.3,7122.3]])

    def test_island_retries_missing_reading_and_keeps_only_verified_input(self):
        missing=b'Churchill Falls Generation</h3><button>800 MW </button><p>AS OF <strong>12/6/2026 7:39 PM</strong>'
        good=b'Current Island System Demand</h3><button>1402 MW </button><p>AS OF <strong>12/6/2026 7:40 PM</strong>'
        with TemporaryDirectory() as tmp, patch.object(regional,'FOLDER',Path(tmp)), patch.object(regional,'sleep') as wait:
            with patch.object(regional,'get',side_effect=[missing,good]):
                regional.refresh('nl')
            wait.assert_called_once_with(20)
            path=Path(tmp)/'nl.json'
            saved=path.read_bytes()
            record=json.loads(saved)
            self.assertEqual(record['rows'],[['2026-12-06T19:40',[1402]]])
            self.assertEqual(record['inputs']['latest']['sha256'],hashlib.sha256(good).hexdigest())
            wait.reset_mock()
            with patch.object(regional,'get',return_value=missing) as request:
                with self.assertRaises(regional.MissingIslandDemand):regional.refresh('nl')
            self.assertEqual(request.call_count,4)
            self.assertEqual([c.args[0] for c in wait.call_args_list],[20,60,120])
            self.assertEqual(path.read_bytes(),saved)

    def test_island_recovery_and_limits(self):
        from unittest.mock import Mock
        from urllib.error import HTTPError
        good=b'Current Island System Demand </h3><button class="value"> 1,402 MW </button><p>AS OF <strong>12/6/2026 7:40 PM </strong>'
        with patch.object(regional,'sleep') as pause:
            read=Mock(side_effect=[TimeoutError(), b'missing',b'missing',good])
            self.assertEqual(regional.island_snapshot(read),[['2026-12-06T19:40',[1402]]])
            self.assertEqual(pause.call_count,3)
            for code in (403,429):
                denied=Mock(side_effect=HTTPError(regional.NL,code,'',{},None))
                with self.assertRaises(HTTPError):regional.island_snapshot(denied)
                self.assertEqual(denied.call_count,1)
            with patch.object(regional,'monotonic',side_effect=[0,329]):
                with self.assertRaises(TimeoutError):regional.island_snapshot(Mock(side_effect=TimeoutError()))
            self.assertEqual(pause.call_count,3)

    def test_island_rejects_older_report_without_touching_archive(self):
        def page(hour):
            return f'Current Island System Demand</h3><button>1,221 MW </button><p>AS OF <strong>12/6/2026 {hour}:20 PM</strong>'.encode()
        with TemporaryDirectory() as tmp, patch.object(regional,'FOLDER',Path(tmp)),patch.object(regional,'get',side_effect=[page(2),page(2),page(1)]):
            regional.refresh('nl')
            regional.refresh('nl')
            path=Path(tmp)/'nl.json'
            saved=path.read_bytes()
            self.assertEqual(json.loads(saved)['rows'],[['2026-12-06T14:20',[1221]]])
            with self.assertRaises(ValueError):regional.refresh('nl')
            self.assertEqual(path.read_bytes(),saved)
