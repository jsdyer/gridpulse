"""Build provincial pages from independent MW archives and monthly MWh records."""
import csv
from collections import defaultdict
from html import escape
import json
from urllib.parse import urlencode
from atlantic_power import PROVINCES, PEI_PROVINCE, BALANCE_COLUMNS
from result_pages import link, table, slug


def load(path):
    return json.loads(path.read_text())


def configure(stage):
    folder=stage/'data'
    original=load(folder/'series.json')
    for series in original['series']:
        key=series['id']
        series['checked_at']=original['captured']
        series['label']='Hourly BC Hydro load' if key=='bc' else 'Saved point reports'
        if key not in PROVINCES:
            continue
        if key=='ns':
            supplement=load(folder/'atlantic/ns-points.json')
            rows=dict(series['rows'])
            rows.update(dict(supplement['rows']))
            series.update(supplement,rows=sorted(rows.items()))
        else:
            series['defaultFeed']='archive'
            series['note']+=' These original point captures carry UTC offset labels.'
        archive='pe-archive' if key=='pe' else 'ns-hourly'
        meta=load(folder/'atlantic'/f'{archive}.json')
        series['archive']={'label':meta['label'],'path':'data/atlantic/'+archive+'.json'}
    (folder/'series.json').write_text(json.dumps(original,ensure_ascii=False,separators=(',',':'))+'\n')


def balance_csv(path,history):
    with path.open('w',newline='') as f:
        out=csv.writer(f)
        out.writerow(['Month',*[v for c in BALANCE_COLUMNS for v in (c+' (MWh)',c+' status')]])
        for month,components in sorted(history.items()):
            out.writerow([month,*[v for c in BALANCE_COLUMNS for v in components[c]]])


def guide(stage,tool,series):
    province=series['id']
    name=PROVINCES[province]
    grid=tool['url']
    archive=load(stage/series['archive']['path'])
    balance=load(stage/'data/atlantic/balance.json')
    history=balance['history'][province]
    first_month,last_month=min(history),max(history)
    rows=archive['rows']
    by_day=defaultdict(list)
    for when,values in rows:
        if values[0] is not None:
            by_day[when[:10]].append(values[0])
    quick=grid+'?'+urlencode({'series':province,'source':'archive'})
    daily=[]
    for day,data in sorted(by_day.items(),reverse=True)[:12]:
        daily.append([day,len(data),f'{min(data):,.2f}',f'{max(data):,.2f}'])
    latest,values=rows[-1]
    title=f'{name} electricity load, generation and receipts'
    intro=(f"{name} has {len(rows):,} saved {archive['label'].lower()} readings from {rows[0][0][:10]} through {latest[:10]}. "
           f"Monthly electricity generation, receipts, deliveries and availability cover {first_month} through {last_month}.")
    body='<h2>Load observations in megawatts</h2><p>'+escape(archive['note'])+'</p>'
    body+=table('Values reported at '+latest,['Measurement','MW'],[(m.removesuffix(' (MW)'),f'{v:,.2f}' if v is not None else 'Unreported') for m,v in zip(archive['columns'],values)])
    body+='<p>'+link(quick,'Search and export this archive')+' · '+link(archive['source'],archive['publisher'])+'</p>'
    if province=='ns':
        stamp,values=series['rows'][-1]
        body+='<p>Latest saved operator report at '+escape(stamp)+' local time, using two-minute averages.</p>'
        body+=table('Nova Scotia Power current-report capture',['Measurement','MW'],[(m.removesuffix(' (MW)'),f'{v:,.2f}' if v is not None else 'Unreported') for m,v in zip(series['columns'],values)])
        body+='<p>'+link(grid+'?series=ns&source=point','Explore captured load and wind')+' · '+link(series['source'],'Operator’s current report')+'</p>'
    else:
        body+='<p>'+link(PEI_PROVINCE,'Provincial renewable energy indicators and gauge definitions')+'</p>'
    body+=table('Recent reported load by date',['Date','Samples','Minimum MW','Maximum MW'],daily)
    body+='<h2>Monthly electricity supply in megawatt hours</h2><p>Receipts are electricity received from outside the province. Deliveries move electricity out. Availability is the published supply within the province. Monthly energy totals and point-in-time load readings have different units.</p>'
    monthly=[]
    for month,components in sorted(history.items(),reverse=True)[:12]:
        values=[]
        for col in BALANCE_COLUMNS:
            val,flag=components[col]
            values.append((f'{val:,}' if val is not None else 'Unreported')+(' ['+flag+']' if flag else ''))
        monthly.append([month,*values])
    body+=table('Latest 12 months from Statistics Canada table 25-10-0016-01',['Month','Generated MWh','Received MWh','Delivered MWh','Available MWh'],monthly)
    export='data/atlantic/'+province+'-monthly-electricity.csv'
    balance_csv(stage/export,history)
    body+='<p>'+link(grid+export,'Download all months with source flags (CSV)')+' · '+link(balance['source'],'Statistics Canada table 25-10-0016-01')+'</p>'
    body+='<p>'+link(grid+'monthly-generation/?'+urlencode({'facet':name}),'Search monthly generation types in '+name)+' · '+link(grid+'monthly-generation/?'+urlencode({'cmp-a':'Prince Edward Island','cmp-b':'Nova Scotia'})+'#compare','Compare PEI and Nova Scotia generation by source')+'</p>'
    return slug(name),name,title,intro,body
