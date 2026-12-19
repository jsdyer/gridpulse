"""Refresh small, validated series and publish a credential-free health receipt."""
from base64 import b64encode
from datetime import datetime, timezone, timedelta
import re
from zoneinfo import ZoneInfo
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


def oauth_status(error):
    # A bad request alone is not evidence that either credential is wrong.
    known = ('invalid_client', 'unauthorized_client', 'invalid_grant', 'invalid_token',
             'invalid_request', 'unsupported_grant_type', 'invalid_scope')
    code = None
    try:
        body = json.loads(error.read(8192))
        if isinstance(body, dict):
            code = body.get('error')
    except (ValueError, OSError):
        pass
    header = (error.headers or {}).get('WWW-Authenticate', '')
    for key in known:
        if code == key or 'error="'+key+'"' in header:
            print('OAuth failure category', key)
            if key in ('invalid_client', 'unauthorized_client', 'invalid_token'):
                return 'rejected'
            break
    return classify(error.code)


def fetch(url, headers, *, data=None):
    req = Request(url, data=data, headers={'User-Agent': 'CoolCode.ca/1.0 public series', 'Accept': 'application/json', **headers})
    try:
        with build_opener(RefuseRedirect).open(req, timeout=35) as response:
            raw = response.read(3_000_001)
    except urllib.error.HTTPError as err:
        print('Provider HTTP status', int(err.code))
        raise SourceError(oauth_status(err) if err.code in (400, 401, 403) and data is not None else classify(err.code)) from None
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


def recent_rejection(root, keys, checked):
    # Don't retry a rejected account with each nearby code push. An explicit
    # dispatch after rotation or a scheduled check always makes a fresh request.
    try:
        prior = json.loads((root/'api-health.json').read_text())
        rows = [next(row for row in prior if row['key'] == key) for key in keys]
        if all(row['status'] == 'rejected' and row['checkedAt'] == rows[0]['checkedAt']
               and timedelta() <= checked-datetime.fromisoformat(row['checkedAt']) < timedelta(hours=1)
               for row in rows):
            return rows
    except (StopIteration, OSError, ValueError, KeyError, TypeError):
        pass
    return []


def refresh(root, providers, clock, env):
    receipt = []
    checked = clock.isoformat(timespec='seconds').replace('+00:00', 'Z')
    for config, (filename, collect) in providers.items():
        path = root / filename
        last = json.loads(path.read_text())['captured'] if path.exists() else None
        keys = (config,) if isinstance(config, str) else config
        values = tuple(env.get(key, '').strip() for key in keys)
        secret = values[0] if len(keys) == 1 else values
        status = 'missing'
        if all(values):
            if env.get('GITHUB_EVENT_NAME') == 'push' and (prior := recent_rejection(root, keys, clock)):
                print('::error::Retained recent rejection for', ', '.join(keys), '· run Pages after replacing credentials')
                receipt.extend(prior)
                continue
            try:
                today = clock.astimezone(PARIS).date() if keys == RTE_KEYS else clock.date()
                sample = collect(secret, today)
                if not sample.get('rows'):
                    raise ValueError('no validated observations')
                payload = json.dumps(dict(sample, captured=checked), allow_nan=False, separators=(',', ':'))
                if any(value in payload for value in values):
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
        for key, value in zip(keys, values):
            result = 'pending' if status == 'missing' and value else status
            if result != 'ok':
                print(f'::error::{key} check failed ({result}). Keeping any previously validated data.')
            else:
                print(f'Validated {key} · {len(sample["rows"])} records')
            receipt.append(dict(key=key, status=result, checkedAt=checked, lastSuccessAt=last))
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


RTE_KEYS = ('RTE_CLIENT_ID', 'RTE_CLIENT_SECRET')
PARIS = ZoneInfo('Europe/Paris')


def rte_time(text):
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        raise ValueError('unqualified time')
    return moment.astimezone(timezone.utc)


def rte_rows(reply, start, end):
    # Work in elapsed UTC minutes between French midnights, even when clocks move.
    first, limit = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    series = reply['actual_generations_per_production_type']
    print('RTE production series received', len(series))
    if not 2 <= len(series) <= 48:
        raise ValueError('unexpected production type count')
    tables = {}
    step = None
    for item in series:
        code = item['production_type']
        if isinstance(code, dict):
            code = code['code']
        if not re.fullmatch('[A-Z][A-Z_0-9]{1,63}', code) or code in tables:
            raise ValueError('invalid or duplicate production type')
        values = item['values']
        data = tables[code] = {}
        for obs in values:
            at, stop = rte_time(obs['start_date']), rte_time(obs['end_date'])
            if at < first or at >= limit:
                raise ValueError('wrong day')
            if step is None:
                step = stop-at
                print('RTE interval seconds', step.total_seconds())
                if step not in {timedelta(minutes=i) for i in (5, 10, 15, 30, 60)}:
                    raise ValueError('unknown step')
            if stop-at != step or (at-first) % step or at in data:
                raise ValueError('mixed cadence, unaligned or duplicate')
            value = obs['value']
            data[at] = None if value is None else number(value, -150000, 150000)
    if step is None or not {'NUCLEAR', 'SOLAR'} <= tables.keys():
        raise ValueError('required series absent')
    slots = (limit-first)//step
    codes = sorted(tables)
    if any(sum(v is not None for v in data.values()) < 0.95*slots for data in tables.values()):
        raise ValueError('incomplete day')
    rows = []
    for i in range(slots):
        at = first+i*step
        rows.append([at.strftime('%Y-%m-%dT%H:%MZ'), *(tables[c].get(at) for c in codes)])
    return dict(day=start.date().isoformat(), step=step//timedelta(minutes=1), types=codes, rows=rows)


def france(credentials, today):
    # Client credentials grant using HTTP Basic over TLS.
    auth = b64encode(':'.join(credentials).encode()).decode()
    host = 'https://digital.iservices.rte-france.com'
    print('RTE authentication')
    token = fetch(host+'/token/oauth/', {
        'Authorization': 'Basic '+auth,
        'Content-Type': 'application/x-www-form-urlencoded',
    }, data=b'').get('access_token')
    if not isinstance(token, str) or not token.strip() or '\n' in token or '\r' in token:
        raise SourceError('rejected')
    end = datetime.combine(today, datetime.min.time(), tzinfo=PARIS)
    start = end-timedelta(days=1)
    query = urlencode(dict(start_date=start.isoformat(), end_date=end.isoformat()))
    print('RTE generation request', start.date())
    reply = fetch(host+'/open_api/actual_generation/v1/actual_generations_per_production_type?'+query,
                  {'Authorization': 'Bearer '+token})
    sample = rte_rows(reply, start, end)
    content = json.dumps(sample)
    if auth in content or token in content:
        raise ValueError('reflected credential')
    return sample


PROVIDERS = {'FINGRID_API_KEY': ('fingrid.json', finland), RTE_KEYS: ('rte.json', france)}
if __name__ == '__main__':
    refresh(ROOT / 'web', PROVIDERS, datetime.now(timezone.utc), os.environ)
