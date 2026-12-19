"""Save RTE's public quarter-hourly national series separately when the API lacks a current day."""
from datetime import datetime, timedelta, timezone
import json
from urllib.parse import urlencode

from provider import PARIS, ROOT, fetch, rte_rows, rte_time

SOURCE = 'https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/eco2mix-national-tr/records'
# Keep éCO2mix's broad categories separate. No sums with their components.
FIELDS = {
    'nucleaire': 'NUCLEAR', 'solaire': 'SOLAR',
    'eolien_terrestre': 'WIND_ONSHORE', 'eolien_offshore': 'WIND_OFFSHORE',
    'hydraulique': 'HYDRO', 'pompage': 'PUMPING',
    'fioul': 'FOSSIL_OIL', 'charbon': 'FOSSIL_HARD_COAL', 'gaz': 'FOSSIL_GAS',
    'bioenergies': 'BIOENERGY',
}


def normalize(body, start, end):
    records = body['results']
    if len(records) != body['total_count'] or len(records) > 100:
        raise ValueError('truncated page')
    columns = {field: [] for field in FIELDS}
    for record in records:
        if record['perimetre'] != 'France':
            raise ValueError('wrong national series')
        at = rte_time(record['date_heure'])
        stop = at + timedelta(minutes=15)
        for field, values in columns.items():
            values.append(dict(start_date=at.isoformat(), end_date=stop.isoformat(), value=record[field]))
    series = [dict(production_type=FIELDS[k], values=v) for k,v in columns.items()]
    return rte_rows(dict(actual_generations_per_production_type=series), start, end)


def capture(root, now):
    end = datetime.combine(now.astimezone(PARIS).date(), datetime.min.time(), tzinfo=PARIS)
    start = end - timedelta(days=1)
    for filename in ('rte.json', 'eco2mix.json'):
        path = root / filename
        if path.exists() and json.loads(path.read_text())['day'] == start.date().isoformat():
            print('Already have a validated day in', filename)
            return
    query = urlencode({'where': "date = '"+start.date().isoformat()+"'", 'order_by': 'date_heure ASC',
                       'limit': 100, 'select': ','.join(['perimetre', 'date_heure', *FIELDS])})
    sample = normalize(fetch(SOURCE+'?'+query, {}), start, end)
    sample['captured'] = now.isoformat(timespec='seconds').replace('+00:00','Z')
    path = root/'eco2mix.json'
    path.write_text(json.dumps(sample, allow_nan=False, separators=(',',':'))+'\n')
    print('Saved', len(sample['rows']), 'éCO2mix readings for', sample['day'])


if __name__ == '__main__':
    try:
        capture(ROOT/'web', datetime.now(timezone.utc))
    except Exception as error:
        print('::error::No fresh éCO2mix edition. Keeping prior validated captures.',type(error).__name__)
