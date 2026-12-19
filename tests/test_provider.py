from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import provider as p

NOW = datetime(2026, 7, 1, tzinfo=timezone.utc)


class Health(unittest.TestCase):
    def test_error_classification(self):
        self.assertEqual([p.classify(i) for i in [401,403,429,400,503]],
                         ['rejected','rejected','quota','invalid','upstream'])

    def test_missing_invalid_rejected_keep_last_and_recover(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            def sample(secret, today):
                if secret == 'blocked-value':
                    raise p.SourceError('rejected')
                return {'rows': [] if secret == 'bad-value' else [1]}
            def attempt(value, date=NOW):
                with patch('builtins.print') as out:
                    receipt = p.refresh(root, {'KEY_NAME':('sample.json',sample)}, date, {'KEY_NAME':value})[0]
                self.assertEqual(set(receipt), {'key','status','checkedAt','lastSuccessAt'})
                if value:
                    self.assertNotIn(value, str(out.call_args_list)+json.dumps(receipt))
                return receipt
            self.assertIsNone(attempt('')['lastSuccessAt'])
            initial = attempt('valid-value')
            captured = (root/'sample.json').read_bytes()
            for value, expected in [('', 'missing'), ('bad-value','invalid'), ('blocked-value','rejected')]:
                result = attempt(value, NOW+timedelta(days=2))
                self.assertEqual(result['status'], expected)
                self.assertEqual(result['lastSuccessAt'],initial['checkedAt'])
                self.assertEqual((root/'sample.json').read_bytes(), captured)
            self.assertEqual(attempt('updated-value',NOW+timedelta(days=3))['status'],'ok')
            self.assertNotEqual((root/'sample.json').read_bytes(), captured)

    def test_minute_match_including_zero_wind(self):
        def rows(i):
            t = NOW - timedelta(days=7) + timedelta(minutes=i*15)
            return dict(startTime=t.isoformat(),endTime=(t+timedelta(minutes=15)).isoformat(),datasetId=75,value=i)
        records = [rows(i) for i in reversed(range(672))]
        def parse():
            return p.intervals({'data':records},75,NOW-timedelta(days=7),NOW)
        self.assertEqual(parse()[NOW-timedelta(days=7)],0)
        records[0] = rows(1)
        with self.assertRaises(ValueError):
            parse()
        records[0] = rows(671)
        records.pop()
        self.assertNotIn(NOW-timedelta(days=7), parse())
        del records[100:111]
        with self.assertRaises(ValueError):
            parse()


class France(unittest.TestCase):
    def example(self, end=NOW.date()):
        self.end = datetime.combine(end, datetime.min.time(), tzinfo=p.PARIS)
        self.start = self.end - timedelta(days=1)
        at = self.start.astimezone(timezone.utc)
        series = []
        for code in ('NUCLEAR','SOLAR'):
            t = at
            values = []
            while t < self.end:
                stop = t+timedelta(minutes=15)
                values.append(dict(start_date=t.isoformat(), end_date=stop.isoformat(), value=len(values)))
                t = stop
            series.append(dict(production_type=code, values=values))
        self.values = series[-1]['values']
        return dict(actual_generations_per_production_type=series)

    def test_dst_utc_alignment_and_gaps(self):
        for date, size in [('2026-03-30',92),('2026-10-26',100)]:
            data = self.example(datetime.fromisoformat(date).date())
            self.values.pop(3)
            sample = p.rte_rows(data, self.start, self.end)
            self.assertEqual(len(sample['rows']),size)
            self.assertEqual(sample['rows'][0][1:], [0,0])
            self.assertEqual(sample['rows'][3][1:], [3,None])

    def test_bad_interval_rejected(self):
        for change in [dict(value=float('nan')),dict(value=True),dict(start_date=NOW.isoformat())]:
            data = self.example()
            self.values[0].update(change)
            with self.assertRaises(ValueError):
                p.rte_rows(data, self.start, self.end)
        data = self.example()
        del self.values[5:14]
        with self.assertRaises(ValueError):
            p.rte_rows(data, self.start, self.end)

    def test_paired_check_and_retention(self):
        with TemporaryDirectory() as directory, patch('provider.fetch') as fetch, patch('builtins.print') as out:
            root = Path(directory)
            creds = dict(zip(p.RTE_KEYS, ['app-value','password-value']))
            def attempt(env, days):
                receipt = p.refresh(root,{p.RTE_KEYS:('rte.json',p.france)}, NOW+timedelta(days=days), env)
                self.assertEqual([r['key'] for r in receipt],list(p.RTE_KEYS))
                for key in ('checkedAt','lastSuccessAt'):
                    self.assertEqual(receipt[0][key],receipt[1][key])
                return [r['status'] for r in receipt], receipt[0]['lastSuccessAt']
            self.assertEqual(attempt({'RTE_CLIENT_ID':'app-value'},0),(['pending','missing'],None))
            fetch.assert_not_called()
            fetch.side_effect = [dict(access_token='stub-bearer'), self.example()]
            status, last = attempt(creds,0)
            self.assertEqual(status,['ok','ok'])
            self.assertEqual(fetch.call_args_list[0].kwargs['data'],b'')
            self.assertEqual(fetch.call_args.args[1]['Authorization'],'Bearer stub-bearer')
            self.assertIn('%2B02%3A00',fetch.call_args.args[0])
            data = (root/'rte.json').read_bytes()
            for result, expected in [(p.SourceError('rejected'),'rejected'), (ValueError('stub-bearer'),'invalid')]:
                fetch.side_effect = result
                self.assertEqual(attempt(creds,1),([expected]*2,last))
                self.assertEqual((root/'rte.json').read_bytes(),data)
            for value in (*creds.values(),'stub-bearer'):
                self.assertNotIn(value,str(out.call_args_list)+(root/'api-health.json').read_text()+data.decode())

    def test_oauth_bad_request_category(self):
        from io import BytesIO
        from urllib.error import HTTPError
        for code, expected in [('invalid_request','invalid'),('invalid_client','rejected'),('arbitrary','invalid')]:
            data = json.dumps({'error':code,'error_description':'do-not-print'}).encode()
            with patch('builtins.print') as out:
                self.assertEqual(p.oauth_status(HTTPError('',400,'',{},BytesIO(data))),expected)
            self.assertNotIn('do-not-print',str(out.call_args_list))
            self.assertNotIn('arbitrary',str(out.call_args_list))

    def test_rejected_push_retains_actual_check_time_and_manual_run_recovers(self):
        with TemporaryDirectory() as directory, patch('provider.fetch') as fetch, patch('builtins.print'):
            root = Path(directory)
            env = dict(zip(p.RTE_KEYS, ['example-app','example-password']))
            src = {p.RTE_KEYS:('rte.json',p.france)}
            fetch.side_effect = p.SourceError('rejected')
            failed = p.refresh(root,src,NOW,env)
            attempt = NOW+timedelta(minutes=30)
            self.assertEqual(p.refresh(root,src,attempt,dict(env,GITHUB_EVENT_NAME='push')),failed)
            self.assertEqual(fetch.call_count,1)
            fetch.side_effect = [dict(access_token='stub-bearer'),self.example()]
            manual = p.refresh(root,src,attempt,dict(env,GITHUB_EVENT_NAME='workflow_dispatch'))
            self.assertEqual([r['status'] for r in manual],['ok','ok'])

    def test_public_capture_never_changes_health_or_authenticated_data(self):
        import eco2mix as eco
        with TemporaryDirectory() as directory, patch('eco2mix.fetch') as fetch:
            root = Path(directory)
            (root/'api-health.json').write_text('[{"status":"rejected"}]')
            (root/'rte.json').write_text('{"day":"2026-06-28"}')
            self.example()
            rows = [dict(perimetre='France',date_heure=x['start_date'],**dict.fromkeys(eco.FIELDS,0))
                    for x in self.values]
            rows[0]['pompage'] = -320
            fetch.return_value = dict(results=rows,total_count=len(rows))
            eco.capture(root,NOW)
            sample = json.loads((root/'eco2mix.json').read_text())
            self.assertEqual(sample['day'],'2026-06-30')
            self.assertEqual(sample['rows'][0][sample['types'].index('PUMPING')+1],-320)
            self.assertEqual((root/'api-health.json').read_text(),'[{"status":"rejected"}]')
            self.assertEqual((root/'rte.json').read_text(),'{"day":"2026-06-28"}')
            eco.capture(root,NOW)
            self.assertEqual(fetch.call_count,1)
            self.assertEqual(fetch.call_args.args[1],{})
            rows[0]['perimetre']='other'
            with self.assertRaises(ValueError):
                eco.normalize(fetch.return_value,self.start,self.end)
