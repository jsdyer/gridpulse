"""Refresh an independently dated official-source collection without touching app captures."""
from datetime import datetime,timezone
from html import escape
from comparison import render as render_comparison
import json
import os
from pathlib import Path
import shutil
import tempfile
from urllib.request import Request,urlopen
ROOT=Path(__file__).resolve().parents[1]

def refresh(collect, root=ROOT):
    cfg=json.loads((root/'feature.json').read_text())
    folder=root/'web'/cfg['route']
    source_dir=os.environ.get('COOLCODE_SOURCE_CACHE')
    with tempfile.TemporaryDirectory() as work:
        def get(name,url):
            if source_dir:return (Path(source_dir)/name).resolve(strict=True)
            with urlopen(Request(url,headers={'User-Agent':'CoolCode source collection (+https://coolcode.ca/)'}),timeout=180) as response:
                path=Path(work)/name
                with path.open('wb') as dest:shutil.copyfileobj(response,dest)
            return path
        rows,period=collect(get,cfg)
        if not rows or not period or any(len(r)!=len(cfg['columns']) for r in rows):raise ValueError('Incomplete feature records')
        data={'columns':cfg['columns'],'rows':rows,'facet':cfg['facet'],'link':cfg.get('link'),'default':cfg.get('default',''),'period':period,'checked':datetime.now(timezone.utc).date().isoformat()}
        folder.mkdir(parents=True,exist_ok=True)
        serialized = json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n'
        records_file = folder / 'records.json'
        status_file = folder / 'status.json'
        if records_file.is_file() and status_file.is_file() and records_file.read_text() == serialized:
            build_feature(root)
            return
        tmp = folder / 'records.tmp'
        tmp.write_text(serialized)
        tmp.replace(records_file)
        checked_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
        status_file.write_text(json.dumps({'checked_at': checked_at, 'records': len(rows), 'period': period}, ensure_ascii=False) + '\n')
        build_feature(root)

def build_feature(root):
    cfg=json.loads((root/'feature.json').read_text());folder=root/'web'/cfg['route']; data=json.loads((folder/'records.json').read_text())
    def esc(t):return escape(str(t),quote=True)
    rows=data['rows']; selected=[r for r in rows if cfg.get('example','').casefold() in ' '.join(map(str,r)).casefold()]
    if not selected:raise ValueError('The configured example has no published records')
    def cells(r):
        return ''.join('<td>'+esc(v if v not in ('',None) else '—')+'</td>' for i,v in enumerate(r) if i!=data.get('link'))
    heading=''.join('<th>'+esc(c)+'</th>' for i,c in enumerate(cfg['columns']) if i!=data.get('link'))
    source_links=' · '.join(f'<a href="{esc(url)}">{esc(name)}</a>' for name,url in cfg['sources'])
    canonical='https://coolcode.ca/'+cfg['repo']+'/'+cfg['route']+'/'
    html=(root/'scripts/feature.html').read_text()
    values={'title':esc(cfg['title']),'description':esc(cfg['description']),'note':esc(cfg['note']),'canonical':canonical,'repo':cfg['repo'],'parent':esc(cfg['parent']),'period':esc(data['period']),'checked':esc(data['checked']),'count':f'{len(rows):,}','heading':heading,'rows':''.join('<tr>'+cells(row)+'</tr>' for row in selected[:12]),'label':esc(cfg['columns'][cfg['facet']]),'example':esc(cfg['example']),'sources':source_links}
    for k,v in values.items():html=html.replace('{{'+k+'}}',v)
    html = html.replace('<!--peer-comparison-->', render_comparison(rows))
    (folder/'index.html').write_text(html)
