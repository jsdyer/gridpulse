from pathlib import Path
import json, sys, unittest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import national, producers


class NationalTests(unittest.TestCase):
    def test_matching_windows_and_gaps(self):
        dates=national.months('2026-09',12,12)
        self.assertEqual((dates[0],dates[-1]),('2024-10','2025-09'))
        series={m:(0,'') for m in dates}
        self.assertEqual(national.aggregate(series,dates),(0,''))
        del series[dates[1]]
        self.assertEqual(national.aggregate(series,dates),(None,''))

    def test_use_published_total_and_avoid_double_count(self):
        rows=[[kind,'Canada',month,n,''] for kind,n in [
            (national.TOTAL,100),('Total electricity production from combustible fuels',35),
            ('Total electricity production from biomass',10)] for month in ['2025-01','2026-01']]
        feed,record,summary=national.national(rows,'2026-01-01','/gridpulse/')
        self.assertEqual(feed['rows'][0][1][:3],[100,None,35])
        self.assertIn('35.0% of Canada',record[-1])
        self.assertIn('100 MWh',summary)
        self.assertNotIn('10.0% of Canada',record[-1])

    def test_producer_history_is_separate_and_preserves_flags(self):
        snap=json.loads((ROOT/'web/monthly-generation/producers.json').read_text())
        for key in producers.PLACES:
            view=producers.feed(snap,key)
            self.assertEqual(len(view['columns']),3)
            self.assertEqual(len(view['flags']),len(view['rows']))
        for key in ['nu','nt']:
            self.assertIn('id="shift"',producers.northern(snap,key,'/gridpulse/'))
        sample={'checked_at':'2026-01-01','history':{'pe':{'2025-01':[[10,''],[10,'r'],[None,'..']]}}}
        view=producers.feed(sample,'pe')
        self.assertEqual(view['rows'][0][1],[10,10,None])
        self.assertEqual(view['flags']['2025-01'],['','r','..'])
