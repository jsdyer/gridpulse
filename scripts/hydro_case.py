"""Publish the dated hydro comparison from Statistics Canada's provincial rows."""
from html import escape
import json
from urllib.parse import urlencode

ROUTE='monthly-generation/quebec-bc-hydro-2026-08/'
PATH='https://coolcode.ca/gridpulse/'+ROUTE


def render(stage):
    data=json.loads((stage/'monthly-generation/records.json').read_text())
    month='2026-08'
    regions=['Quebec','British Columbia']
    measures={r[0] for r in data['rows'] if r[2]==month}
    total_name='Total all types of electricity generation'
    if 'Hydraulic turbine' not in measures or total_name not in measures:
        raise ValueError('Missing August 2026 generation inputs')
    rows={(r[1],r[0]):r for r in data['rows'] if r[2]==month and r[1] in regions}
    body=[]
    for region in regions:
        hydro=rows[(region,'Hydraulic turbine')]
        total=rows[(region,total_name)]
        share=hydro[5]
        if share=='' or not total[3]:
            raise ValueError('Hydro comparison requires both denominators')
        flag=' · '.join(f'{label}: {r[4]}' for label,r in [('Hydro',hydro),('Total',total)] if r[4]) or '—'
        body.append(f'<tr><th scope="row">{escape(region)}</th><td>{hydro[3]:,}</td><td>{total[3]:,}</td><td>{share:.2f}%</td><td>{escape(flag)}</td></tr>')
    q,b=(rows[(region,'Hydraulic turbine')] for region in regions)
    text=(f'Quebec generated {q[3]:,} MWh of hydroelectricity in August 2026, compared with {b[3]:,} MWh in British Columbia. '
          f'Hydraulic turbines supplied {q[5]:.2f}% of Quebec’s local generation and {b[5]:.2f}% of British Columbia’s.')
    url='../?'+escape(urlencode({'cmp-period':month,'cmp-a':regions[0],'cmp-b':regions[1]}))+'#compare'
    title='Quebec and BC hydroelectric generation in August 2026'
    html=f'''<!doctype html><html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} · Grid Pulse</title><meta name="description" content="{escape(text,quote=True)}"><link rel="canonical" href="{PATH}"><link rel="stylesheet" href="../style.css"><link rel="icon" href="../../transmission/tower.svg"></head><body>
<header><a href="/">CoolCode</a><a href="../../">Grid Pulse</a></header><main><h1>{title}</h1><p class="intro">{escape(text)}</p>
<p><small>No CoolCode account · No ads · <a href="/about/#our-commitments">How CoolCode works</a></small></p>
<div class="scroll"><table><caption>All classes of electricity producer · August 2026</caption><thead><tr><th>Province</th><th>Hydraulic turbine generation (MWh)</th><th>All generation (MWh)</th><th>Hydro share</th><th>Source status flags</th></tr></thead><tbody>{''.join(body)}</tbody></table></div>
<p>The denominator is the published provincial total for all generation types in the same month. Imports and customer demand are separate measures. The percentage-point difference between these hydro shares was {abs(q[5]-b[5]):.2f}.</p>
<p><a href="{url}">Open this comparison and change the month or provinces</a> · <a href="../ontario/">Ontario generation by source</a>.</p>
<p>Source checked {escape(data['checked'])}. <a href="https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=2510001501">Statistics Canada table 25-10-0015-01</a>.</p></main><footer><a href="/report/?tool=gridpulse">Report an issue</a></footer><script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script></body></html>'''
    directory=stage/ROUTE
    directory.mkdir(parents=True,exist_ok=True)
    (directory/'index.html').write_text(html,encoding='utf-8')
