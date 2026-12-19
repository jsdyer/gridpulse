"""Refresh small, validated series and publish a credential-free health receipt."""
from datetime import date, datetime, timezone, timedelta
import time
from pathlib import Path
import json
import math
import os
import urllib.error
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]

class RefuseRedirect(HTTPRedirectHandler):
    # Never follow a redirect with a provider credential.
    def redirect_request(self, *args, **kwargs):
        return None


class SourceError(Exception):
    def __init__(self, status):
        self.status = status


def classify(code):
    if code in (401, 403):
        return 'rejected'
    if code == 429:
        return 'quota'
    return 'upstream' if code >= 500 or code in (408, 425) else 'invalid'


def fetch(url, headers):
    req = Request(url, headers={'User-Agent': 'CoolCode.ca/1.0 public series', 'Accept': 'application/json', **headers})
    try:
        with build_opener(RefuseRedirect).open(req, timeout=35) as response:
            raw = response.read(3_000_001)
    except urllib.error.HTTPError as err:
        print('Provider HTTP status', int(err.code))
        raise SourceError(classify(err.code)) from None
    except (OSError, TimeoutError):
        raise SourceError('upstream') from None
    if len(raw) > 3_000_000:
        raise SourceError('invalid')
    try:
        return json.loads(raw.decode('utf-8-sig'))
    except UnicodeDecodeError:
        return json.loads(raw.decode('latin-1'))


def number(value, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError('out of range')
    return value


def refresh(root, providers, clock, env):
    receipt = []
    checked = clock.isoformat(timespec='seconds').replace('+00:00', 'Z')
    for key, (filename, collect) in providers.items():
        path = root / filename
        last = json.loads(path.read_text())['captured'] if path.exists() else None
        secret = env.get(key, '').strip()
        status = 'missing'
        if secret:
            try:
                sample = collect(secret, clock.date())
                if not sample.get('rows'):
                    raise ValueError('no validated observations')
                payload = json.dumps(dict(sample, captured=checked), allow_nan=False, separators=(',', ':'))
                if secret in payload:
                    raise ValueError('reflected credential')
            except SourceError as error:
                status = error.status
            except Exception as error:
                # Never serialize exception text, the upstream body, URL or headers.
                frame = error.__traceback__
                while frame.tb_next:
                    frame = frame.tb_next
                print('Validation failed', type(error).__name__, 'on line', frame.tb_lineno)
                status = 'invalid'
            else:
                path.write_text(payload+'\n')
                status = 'ok'
                last = checked
        if status != 'ok':
            print(f'::error::{key} check failed ({status}). Keeping any previously validated data.')
        else:
            print(f'Validated {key} · {len(sample["rows"])} records')
        receipt.append(dict(key=key, status=status, checkedAt=checked, lastSuccessAt=last))
    (root / 'api-health.json').write_text(json.dumps(receipt, indent=2)+'\n')
    return receipt

def intervals(reply, dataset, first, end):
    raw = reply['data']
    print('Requested series', dataset, 'intervals received', len(raw))
    if len(raw) < 665 or len(raw) >= 1000:
        raise ValueError('unexpected response size')
    data = {}
    for item in raw:
        start = datetime.fromisoformat(item['startTime'])
        stop = datetime.fromisoformat(item['endTime'])
        if item['datasetId'] != dataset or stop-start != timedelta(minutes=15):
            raise ValueError('wrong series or interval')
        if not first <= start < end:
            continue
        if start.minute % 15 or start.second or start.microsecond:
            raise ValueError('unaligned interval')
        if start in data:
            raise ValueError('duplicate interval')
        data[start] = number(item['value'], 1 if dataset == 124 else 0, 50000)
    print('Retained count, first and final slots', len(data), first in data, end-timedelta(minutes=15) in data)
    # Occasional missing intervals remain explicit gaps. Never fill them with 0 MW.
    if len(data) < 665 or max(data) < end-timedelta(hours=1):
        raise ValueError('incomplete week')
    return data


def finland(secret, today):
    end = datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
    first = end-timedelta(days=7)
    query = urlencode(dict(startTime=(first-timedelta(minutes=15)).strftime('%Y-%m-%dT%H:%M:%SZ'),
                           endTime=end.strftime('%Y-%m-%dT00:00:00Z'), pageSize=1000, format='json'))
    tables = {}
    for dataset in (75, 124):
        if tables:
            time.sleep(2.2)
        url = f'https://data.fingrid.fi/api/datasets/{dataset}/data?{query}'
        tables[dataset] = intervals(fetch(url, {'x-api-key':secret}), dataset, first, end)
    if len(tables[75].keys() & tables[124].keys()) < 665:
        raise ValueError('too few coincident intervals')
    slots = [first+timedelta(minutes=i*15) for i in range(672)]
    return dict(rows=[[at.strftime('%Y-%m-%dT%H:%MZ'), tables[75].get(at), tables[124].get(at)]
                      for at in slots])


PROVIDERS = {'FINGRID_API_KEY': ('fingrid.json', finland)}
if __name__ == '__main__':
    refresh(ROOT / 'web', PROVIDERS, datetime.now(timezone.utc), os.environ)
