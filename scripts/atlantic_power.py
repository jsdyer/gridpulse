"""Refresh individual Maritime power feeds and Statistics Canada electricity balances."""
from collections import deque
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
import argparse
import csv
import io
import json
import math
import re
import zipfile

from collect import ROOT, ns_series

FOLDER=ROOT/'web/data/atlantic'
NS_REPORT='https://www.nspower.ca/oasis/monthly-reports/hourly-total-net-nova-scotia-load'
PEI_ARCHIVE='https://energy.reinvented.net/archive/index.php'
PEI_PROVINCE='https://www.princeedwardisland.ca/en/feature/renewable-energy-indicators'
FEDERAL='https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=2510001601'
BALANCE_COLUMNS=['Total generation','Total receipts','Total deliveries','Total electricity available for use within specific geographic border']
EXCHANGE_COLUMNS=['Receipts from other provinces','Deliveries to other provinces','Deliveries to the United States']
PROVINCES={'ns':'Nova Scotia','pe':'Prince Edward Island'}
REGIONS={**PROVINCES,'bc':'British Columbia','ab':'Alberta','sk':'Saskatchewan','mb':'Manitoba',
         'on':'Ontario','qc':'Quebec','nb':'New Brunswick','nl':'Newfoundland and Labrador',
         'yt':'Yukon','nt':'Northwest Territories','nu':'Nunavut'}
TERRITORIES={'yt','nt','nu'}


def get(url,max_bytes):
    with urlopen(Request(url,headers={'User-Agent':'CoolCode Grid Pulse (+https://coolcode.ca/gridpulse/)'}),timeout=75) as response:
        data=response.read(max_bytes+1)
    if len(data)>max_bytes:
        raise ValueError('Reviewed download limit exceeded')
    return data


def number(value):
    if value is None or not value.strip():
        return None
    result=float(value.replace(',',''))
    if not math.isfinite(result):
        raise ValueError('Nonfinite electricity observation')
    return result


def ns_hourly(data):
    reader=csv.reader(io.StringIO(data.decode('utf-8-sig')))
    if not any(row[:3]==['HOUR','Date/time','Load [MW]'] for row in reader):
        raise ValueError('NS Power report header changed')
    observations={}
    for row in reader:
        if not row or not row[0].strip().isdigit():
            continue
        if row[2].strip().lower()=='data lost due to cybersecurity incident':
            continue
        value=number(row[2])
        if value is None:
            continue
        stamp=datetime.strptime(row[1].strip(),'%m/%d/%Y %H:%M' if '/' in row[1] else '%Y-%m-%d %H:%M')
        label=f'{stamp:%Y-%m-%d} HE {stamp.hour or 24:02}'
        if label in observations and observations[label]!=[value]:
            raise ValueError('Duplicate NS hourly label')
        observations[label]=[value]
    return sorted(observations.items())


def ns_archive():
    page=get(NS_REPORT,3_000_000).decode()
    urls={}
    for link in re.findall(r'href="([^"]+)"',page,re.I):
        href=urljoin(NS_REPORT,unescape(link))
        path=urlsplit(href).path
        year=re.search(r'/(20\d\d)[^/]*hourly[^/]*\.csv$',path,re.I)
        if year and urlsplit(href).hostname=='www.nspower.ca':
            urls[int(year[1])]=href
    if not urls:
        raise ValueError('No published annual NS hourly CSV links')
    # January's current-year workbook can be empty until the next monthly update.
    parts=[]
    for year in sorted(urls,reverse=True)[:3]:
        rows=ns_hourly(get(urls[year],5_000_000))
        if rows:
            parts.append((year,rows))
            if len(parts)==2:
                break
    if not parts:
        raise ValueError('No reported hourly Nova Scotia observations')
    rows=sorted(pair for _,annual in parts for pair in annual)
    return {'label':'Hourly net load archive','publisher':'Nova Scotia Power','source':NS_REPORT,
            'note':'Hourly net in-province load. The report lists midnight after hour 23 on the same reporting date, shown here as HE 24. Blank values stay absent. The publisher reports a data loss April 1–25, 2025. Posted in the following calendar month; available files can lag longer.',
            'columns':['Net in-province load (MW)'],'rows':rows}


def pei_rows(data):
    reader=csv.DictReader(io.StringIO(data.decode('utf-8-sig')))
    names=['on-island-load','on-island-wind','on-island-solar','on-island-fossil']
    if not set(['updatetime',*names]).issubset(reader.fieldnames or []):
        raise ValueError('PEI archive header changed')
    # The source is chronological and occasionally contains gaps. Retain at most
    # 15 calendar dates from its newest observation, with a bounded first pass.
    recent=deque(reader,maxlen=5000)
    if not recent:
        raise ValueError('Empty PEI archive')
    cutoff=date.fromisoformat(recent[-1]['updatetime'][:10])-timedelta(days=14)
    rows=[]
    for item in recent:
        stamp=datetime.strptime(item['updatetime'],'%Y-%m-%d %H:%M:%S')
        if stamp.date()<cutoff:
            continue
        values=[number(item[name]) for name in names]
        if any(v is not None for v in values):
            rows.append([stamp.isoformat(timespec='seconds'),values])
    if len(rows)<2:
        raise ValueError('Too few dated PEI archive readings')
    return sorted(rows,key=lambda row:row[0])


def balance_rows(data, *, include_exchanges=False):
    output={p:{} for p in REGIONS}
    exchanges={p:{} for p in REGIONS if p not in TERRITORIES}
    by_name={name:p for p,name in REGIONS.items()}
    with zipfile.ZipFile(io.BytesIO(data)) as z, io.TextIOWrapper(z.open('25100016.csv'),encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            province=by_name.get(row['GEO'])
            component=row['Electric power, components']
            if not province:continue
            if component in BALANCE_COLUMNS:
                bucket=output
            elif include_exchanges and component in EXCHANGE_COLUMNS and province in exchanges:
                bucket=exchanges
            else:
                continue
            if row['UOM']!='Megawatt hours' or row['SCALAR_FACTOR']!='units':
                raise ValueError('Unexpected electricity units')
            month=bucket[province].setdefault(row['REF_DATE'],{})
            if component in month:raise ValueError('Duplicate monthly electricity component')
            month[component]=[int(row['VALUE']) if row['VALUE'] else None,row['STATUS']]
    for code,history in output.items():
        expected={BALANCE_COLUMNS[0],BALANCE_COLUMNS[-1]} if code in TERRITORIES else set(BALANCE_COLUMNS)
        if not history or not all(set(row)==expected for row in history.values()):
            raise ValueError('Incomplete monthly balance')
    if include_exchanges:
        for province, series in exchanges.items():
            if set(series)!=set(output[province]) or not all(set(EXCHANGE_COLUMNS[:2]) <= cells.keys() for cells in series.values()):
                raise ValueError('Incomplete provincial exchange archive')
            if province!='pe' and not any(EXCHANGE_COLUMNS[2] in cells for cells in series.values()):
                raise ValueError('Missing US deliveries series')
        return output,exchanges
    return output


def write(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')
    tmp.replace(path)


def refresh(key):
    checked=datetime.now(UTC).isoformat(timespec='seconds')
    path=FOLDER/(key+'.json')
    if key=='ns-points':
        fresh=ns_series()
        original=json.loads((ROOT/'web/data/series.json').read_text())
        previous=dict(next(s for s in original['series'] if s['id']=='ns')['rows'])
        old=json.loads(path.read_text()) if path.exists() else {}
        previous.update(dict(old.get('rows',[])))
        if previous and fresh['rows'][-1][0]<max(previous):
            raise ValueError('Operator returned a stale timestamp')
        peaks={stamp[:10]:[stamp,values] for stamp,values in old.get('peaks',[])}
        peaks.update({stamp[:10]:[stamp,values] for stamp,values in fresh['peaks']})
        fresh['peaks']=sorted(peaks.values())
        previous.update(dict(fresh['rows']))
        fresh.update(label='Captured two-minute reports',rows=sorted(previous.items()))
    elif key=='ns-hourly':
        fresh=ns_archive()
        if path.exists():
            old=json.loads(path.read_text())['rows']
            if fresh['rows'][-1][0]<old[-1][0]:
                raise ValueError('Older hourly report')
            # Keep completed years when the two rolling publisher files advance.
            first_year=fresh['rows'][0][0][:4]
            fresh['rows']=[r for r in old if r[0][:4]<first_year]+fresh['rows']
    elif key=='pe-archive':
        fresh={'label':'Provincial gauge archive','source':PEI_ARCHIVE,'publisher':'PEI Electricity Data archive',
               'note':'Independent archive of provincial gauges, usually 15 minutes apart. Times are archive clock labels. The utility-scale solar figure includes battery charge and discharge. Net-metered production is outside the provincial gauges. Gaps are retained.',
               'columns':['On-island load (MW)','On-island wind (MW)','Solar plus battery (MW)','Fossil generation (MW)'],
               'rows':pei_rows(get(PEI_ARCHIVE,85_000_000))}
    else:
        url='https://www150.statcan.gc.ca/n1/tbl/csv/25100016-eng.zip?download=1'
        history,exchanges=balance_rows(get(url,15_000_000),include_exchanges=True)
        fresh={'history':history,'columns':BALANCE_COLUMNS,'source':FEDERAL,
               'exchanges':exchanges,'exchange_columns':EXCHANGE_COLUMNS}
    fresh['checked_at']=checked
    if path.exists():
        old=json.loads(path.read_text())
        if key=='balance':
            if any(not previous.keys() <= fresh['history'][p].keys() for p,previous in old['history'].items()):
                raise ValueError('Older Statistics Canada edition')
        elif fresh['rows'][-1][0]<old['rows'][-1][0]:
            raise ValueError('Publisher returned an older latest observation')
    write(path,fresh)
    if key=='balance':
        summary={'checked_at':checked,'latest_month':max(fresh['history']['pe']),'months':len(fresh['history']['pe'])}
    else:
        rows=fresh['rows']
        summary={'checked_at':checked,'measurements':len(rows),'first':rows[0][0],'latest':rows[-1][0]}
    write(FOLDER/(key+'-status.json'),summary)
    print(key,summary)


if __name__=='__main__':
    cmd=argparse.ArgumentParser()
    cmd.add_argument('source',choices=['ns-points','ns-hourly','pe-archive','balance'])
    refresh(cmd.parse_args().source)
