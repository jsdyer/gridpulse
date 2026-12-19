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
