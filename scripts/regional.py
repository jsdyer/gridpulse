"""Independent operator archives. Keep each publisher's definition and clock."""
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
import argparse, csv, gzip, hashlib, io, json, math, re, zipfile

from atlantic_power import get, write

FOLDER=Path(__file__).resolve().parents[1]/'web/data/regional'
ON='https://reports-public.ieso.ca/public/Demand/'
NB='https://tso.nbpower.com/Public/en/system_information_archive.aspx'
QC='https://donnees.hydroquebec.com/explore/dataset/historique-demande-electricite-quebec/?flg=en-us'
AB='https://www.aeso.ca/market/market-and-system-reporting/data-requests/planning-area-hourly-load-and-generation/'
NL='https://nlhydro.com/about-us/our-electricity-system/supply-and-demand/'
NL_JSON='https://nlhydro.com/wp-json/wp/v2/pages/214'
META={
 'on':('IESO',ON,'Hourly Ontario demand',['Ontario demand (MW)'],
       'IESO’s Ontario Demand column reports demand on the provincial grid. The separate Market Demand column is excluded. HE is the hour ending in Eastern Standard Time throughout the year. HE 24 ends at midnight.'),
 'nb':('NB Power',NB,'Hourly demand, load and flows',['NB demand (MW)','NB load (MW)','Flow to PEI (MW)','Flow to Nova Scotia (MW)','Flow to Quebec (MW)','Flow to ISO New England (MW)','Flow to Northern Maine (MW)'],
       'Hourly averages. NB load subtracts estimated transmission losses from demand. Positive flows leave New Brunswick and negative flows enter it. A flow to PEI measures this connection alone. The archive uses local clock labels. We add Atlantic offsets in source order to distinguish the repeated fall hour.'),
 'qc':('Hydro-Québec',QC,'Hourly average demand · historical',['Average demand (MW)'],
       'Hydro-Québec reports average demand for the hour ending at the displayed Québec time. These operational estimates can be revised. They are separate from regulatory filings. We converted timestamps to local time, sorted the records and omitted every entry at duplicated timestamps. These include repeated fall hours. © Hydro-Québec, CC BY-NC 4.0. Non-commercial reuse with attribution.'),
 'ab':('Alberta Electric System Operator (AESO)',AB,'Hourly planning area totals · 2025',['Actual load across planning areas (MW)','Metered load across planning areas (MW)'],
       'For each Mountain Standard Time label in the 2025 AESO file we sum all 42 planning areas, rounded to 0.1 MW. Actual load includes behind-the-fence generation. Metered system load excludes it. These are calculated totals from the planning file.'),
 'nl':('Newfoundland and Labrador Hydro',NL,'Island demand snapshots',['Newfoundland island system demand (MW)'],
       'The utility reports demand on the island of Newfoundland, including system losses. Labrador demand and export commitments are excluded. Each dot is a saved reading at the utility’s displayed clock time. Checks can miss changes. Choose monthly supply for the entire province.')
}

def numeric(s):
    if s is None or s.strip() in ('','NA'): return None
    value=float(s)
    if not math.isfinite(value):raise ValueError('Nonfinite operator reading')
    return int(value) if value.is_integer() else value

def ontario(raw,year):
    lines=raw.decode('utf-8-sig').splitlines()
    header=next(i for i,s in enumerate(lines) if s.startswith('Date,Hour,'))
    rows=[]
    for r in csv.DictReader(lines[header:]):
        day=date.fromisoformat(r['Date'])
        hour=int(r['Hour'])
        if day.year!=year or not 1<=hour<=24:raise ValueError('Unexpected IESO hour')
        rows.append([f'{day} HE {hour:02d}',[numeric(r['Ontario Demand'])]])
    return rows

def new_brunswick(raw,month):
    zone=ZoneInfo('America/Moncton')
    rows=[]
    for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))):
        local=datetime.strptime(r['HOUR'],'%Y-%m-%d %H:%M')
        if not r['HOUR'].startswith(month+'-'):raise ValueError('Wrong NB month')
        repeat=bool(rows and rows[-1][0][:16]==local.isoformat(timespec='minutes'))
        stamp=local.replace(tzinfo=zone,fold=int(repeat))
        if stamp.astimezone(UTC).astimezone(zone)!=stamp:raise ValueError('Invalid Atlantic hour')
        rows.append([stamp.isoformat(timespec='minutes'),[numeric(r[k]) for k in
            ('NB_DEMAND','NB_LOAD','PEI','NOVA_SCOTIA','QUEBEC','ISO_NE','NMISA')]])
    return rows

def nb_download(month):
    # Use the public archive's month/year form and its current ASP.NET fields.
    page=get(NB,1_000_000).decode()
    fields={unescape(k):unescape(v) for k,v in re.findall('<input type="hidden" name="([^"]*)"[^>]*?value="([^"]*)"',page)}
    prefix='ctl00$cphMainContent$'
    fields.update({'__EVENTTARGET':prefix+'lbGetData','__EVENTARGUMENT':'',
                   prefix+'ddlYear':month[:4],prefix+'ddlMonth':str(int(month[-2:]))})
    with urlopen(Request(NB,urlencode(fields).encode()),timeout=60) as response:
        return response.read(2_000_000)

def quebec(raw):
    if raw.startswith(b'\x1f\x8b'):raw=gzip.decompress(raw)
    zone=ZoneInfo('America/Toronto')
    rows=[]
    for r in csv.DictReader(io.StringIO(raw.decode('utf-8-sig')),delimiter=';'):
        stamp=datetime.fromisoformat(r['date'])
        if stamp.tzinfo is None:raise ValueError('Missing Québec offset')
        rows.append([stamp.astimezone(zone).isoformat(timespec='minutes'),[numeric(r['moyenne_mw'])]])
    # Some repeated local hours have two different values at the same UTC
    # instant in the export. Neither value can safely be assigned to an hour.
    counts=Counter(t for t,_ in rows)
    return sorted((r for r in rows if counts[r[0]]==1),key=lambda r:datetime.fromisoformat(r[0]))

def alberta(raw):
    groups=defaultdict(dict)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name,=z.namelist()
        if z.getinfo(name).file_size>90_000_000:raise ValueError('Unexpected AESO file size')
        with io.TextIOWrapper(z.open(name),encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                stamp=datetime.strptime(r['DT_MST'],'%Y-%m-%d %H:%M:%S')
                key=(r['REGION'],r['PLANNING_AREA'])
                if stamp.year!=2025 or key in groups[stamp]:raise ValueError('Unexpected AESO record')
                groups[stamp][key]=[numeric(r['ActLoad']),numeric(r['Load'])]
    areas=set(next(iter(groups.values())))
    if len(areas)!=42 or len(groups)!=8760 or any(set(g)!=areas for g in groups.values()):
        raise ValueError('Incomplete 2025 planning areas')
    return [[stamp.isoformat(timespec='minutes'),[None if None in values else round(math.fsum(values),1)
            for values in zip(*group.values())]] for stamp,group in sorted(groups.items())]

class MissingIslandDemand(ValueError):
    pass

def island(raw):
    html=raw.decode()
    match=re.search(r'Current\s+Island\s+System\s+Demand\s*</h3>\s*<button(?:\s[^>]*)?>\s*(\d{1,3},\d{3}|\d+)\s+MW\s*</button>\s*<p(?:\s[^>]*)?>\s*AS OF\s+<strong>\s*([^<]+)',html,re.I)
    if not match:raise MissingIslandDemand('Missing Newfoundland island demand or its timestamp')
    stamp=datetime.strptime(match[2].strip(),'%m/%d/%Y %I:%M %p')
    value=int(match[1].replace(',',''))
    if not 0<value<10000:raise ValueError('Unexpected island demand')
    return [[stamp.isoformat(timespec='minutes'),[value]]]

def island_from_json(raw):
    # Use only the published rendering of the same public supply-and-demand page.
    page=json.loads(raw)
    if not isinstance(page,dict) or (page.get('id'),page.get('link'),page.get('type'),page.get('status')) != (214,NL,'page','publish'):
        raise ValueError('Unexpected Newfoundland Hydro page')
    content=page.get('content')
    if not isinstance(content,dict) or content.get('protected') is not False or not isinstance(content.get('rendered'),str):
        raise ValueError('Missing public Newfoundland Hydro page content')
    return island(content['rendered'].encode())

def island_snapshot(read):
    # The utility can return a normal page without its live reading.
    # Never substitute another MW figure from the generation sections.
    deadline=monotonic()+330
    use_json=False
    tried_json=False
    for delay in (20,60,120,None):
        try:
            if use_json:
                tried_json=True
                use_json=False
                return island_from_json(read('latest',NL_JSON))
            raw=read('latest',NL)
            # Exchange one scheduled retry for the provider's own alternate
            # representation only when its page advertised that exact endpoint.
            use_json=not tried_json and NL_JSON.encode() in raw
            return island(raw)
        except (MissingIslandDemand, URLError, TimeoutError, ConnectionError) as error:
            if isinstance(error,HTTPError) and (error.code not in (500,502,503,504) or (error.headers or {}).get('Retry-After') is not None):
                raise
            if delay is None or monotonic()+delay>deadline:
                raise
            reason='No labelled Newfoundland island reading' if isinstance(error,MissingIslandDemand) else 'Newfoundland download interrupted'
            print(f'{reason}. Checking again in {delay} seconds.',flush=True)
            sleep(delay)

def check(key,rows):
    if not rows or not any(v[0] is not None for _,v in rows):raise ValueError('No usable demand data')
    times=[datetime.fromisoformat(t).timestamp() if key in ('nb','qc') else t for t,_ in rows]
    if any(a>=b for a,b in zip(times,times[1:])):raise ValueError('Duplicate or reversed timestamps')
    if any(len(v)!=len(META[key][3]) or any(x is not None and not math.isfinite(x) for x in v) for _,v in rows):
        raise ValueError('Invalid readings')

def refresh(key,backfill=False):
    now=datetime.now(UTC)
    path=FOLDER/(key+'.json.gz' if key!='nl' else 'nl.json')
    old=json.loads(gzip.decompress(path.read_bytes()) if key!='nl' else path.read_bytes()) if path.exists() else {'rows':[],'inputs':{}}
    inputs=old['inputs'].copy()
    def read(period,url,request=None):
        raw=request() if request else get(url,32_000_000)
        inputs[period]=dict(url=url,sha256=hashlib.sha256(raw).hexdigest(),checked=now.date().isoformat())
        return raw
    if key=='nl':
        new=island_snapshot(read)
        now=datetime.now(UTC)
        inputs['latest']['checked']=now.date().isoformat()
        if old['rows'] and new[0][0]<old['rows'][-1][0]:raise ValueError('Older island clock')
        rows=[row for row in old['rows'] if row[0]!=new[0][0]]+new
    elif key=='ab':
        rows=alberta(read('2025','https://www.aeso.ca/assets/Uploads/data-requests/Planning-Area-Load/Planning-Area-Load-Hourly-2025.zip'))
    elif key=='qc':
        rows=quebec(read('archive','https://donnees.hydroquebec.com/api/explore/v2.1/catalog/datasets/historique-demande-electricite-quebec/exports/csv'))
    elif key=='on':
        first=2025 if backfill else now.year-1
        rows=[r for r in old['rows'] if int(r[0][:4])<first]
        for year in range(first,now.year+1):
            rows+=ontario(read(str(year),ON+f'PUB_Demand_{year}.csv'),year)
    elif key=='nb':
        end=now.year*12+now.month-1
        first=2025*12 if backfill else end-3
        start=f'{first//12}-{first%12+1:02d}'
        rows=[r for r in old['rows'] if r[0][:7]<start]
        for i in range(first,end):
            month=f'{i//12}-{i%12+1:02d}'
            batch=new_brunswick(read(month,NB,lambda:nb_download(month)),month)
            if len(batch)<24*27:raise ValueError('Incomplete NB month '+month)
            rows+=batch
    check(key,rows)
    if not {r[0] for r in old['rows']} <= {r[0] for r in rows}:raise ValueError('Source lost previously saved hours')
    fresh=dict(checked_at=now.isoformat(timespec='seconds'),inputs=inputs,rows=rows)
    if key=='nl':write(path,fresh)
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp=path.with_suffix('.tmp')
        tmp.write_bytes(gzip.compress(json.dumps(fresh,separators=(',',':')).encode(),mtime=0))
        tmp.replace(path)
    print(key,len(rows),rows[0],rows[-1],flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('key',choices=META)
    parser.add_argument('--backfill',action='store_true')
    args=parser.parse_args()
    refresh(args.key,args.backfill)
