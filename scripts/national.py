"""Compare matching periods in the published generation series."""
from html import escape
from datetime import datetime
from result_pages import link
from atlantic_power import REGIONS

SOURCE = 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=2510001501'
TOTAL = 'Total all types of electricity generation'
# Mutually exclusive recent categories. Biomass is already included in fuels.
MIX = {
    'Hydro': 'Hydraulic turbine',
    'Combustible fuels including biomass': 'Total electricity production from combustible fuels',
    'Nuclear': 'Nuclear steam turbine',
    'Wind': 'Wind power turbine',
    'Solar': 'Solar',
    'Tidal': 'Tidal power turbine',
    'Other': 'Other types of electricity generation',
}


def months(end, count, offset=0):
    y, m = map(int, end.split('-'))
    start = y*12+m-1-offset-count+1
    return [f'{i//12:04}-{i%12+1:02}' for i in range(start, start+count)]


def aggregate(series, dates):
    cells = [series.get(m, (None, '')) for m in dates]
    if any(v is None for v, _ in cells):
        return None, ''
    return sum(v for v, _ in cells), ', '.join(sorted({f for _, f in cells if f}))


def compare(data, place, kind, end, count):
    series = data.get((place, kind), {})
    now, flag = aggregate(series, months(end, count))
    old, prior = aggregate(series, months(end, count, 12))
    delta = None if now is None or old is None else now-old
    return now, old, delta, flag, prior


def amount(n, flag=''):
    if n is None:
        return '—'
    return f'{n:,}' + (' ['+escape(flag)+']' if flag else '')


def change(delta, old):
    if delta is None:
        return 'No comparison'
    return f'{delta:+,} MWh' + (f' ({delta/old:+.1%})' if old else '')


def ranking(title, rows, total):
    rows.sort(key=lambda r: (r[1][0] is None, -(r[1][0] or 0)))
    out = []
    for name, (now, old, delta, flag, prior), target in rows:
        share = now/total if total and now is not None else None
        bar = '' if share is None else (
            f'<span class="track" aria-hidden="true"><i style="width:{100*share:.3f}%"></i></span>'
            f'<small>{share:.1%} of Canada</small>')
        out.append(f'<tr><th scope="row">{link(target,name)}{bar}</th>'
                   f'<td>{amount(now,flag)}</td><td>{amount(old,prior)}</td><td>{change(delta,old)}</td></tr>')
    return (f'<h3>{title}</h3><div class="scroll" tabindex="0" role="region" aria-label="{title}">'
            '<table><thead><tr><th>Share this period</th><th>Generated (MWh)</th>'
            '<th>Year earlier (MWh)</th><th>Change</th></tr></thead><tbody>'+''.join(out)+'</tbody></table></div>')


def drivers(rows):
    changes = [(r[1][2],r[0]) for r in rows if r[1][2] is not None]
    if not changes:
        return ''
    high, low = max(changes), min(changes)
    return ' '.join(f'{name} had the largest {word} ({n:+,} MWh).'
                    for (n,name),word in [(high,'increase'),(low,'decrease')]
                    if (word=='increase' and n>0) or (word=='decrease' and n<0))


def report(data, end, count, grid):
    now, old, delta, flag, prior = compare(data,'Canada',TOTAL,end,count)
    def period(offset):
        dates = months(end,count,offset)
        return ' to '.join(datetime.strptime(m,'%Y-%m').strftime('%B %Y') for m in dict.fromkeys([dates[0],dates[-1]]))
    summary = (f'Canada generated {amount(now,flag)} MWh in {period(0)}. '
               f'In {period(12)} it generated {amount(old,prior)} MWh. '
               f'That is a change of {change(delta,old)}.' if delta is not None else
               f'Canada lacks a complete comparison for {period(0)} and {period(12)}.')
    mix = [(name,compare(data,'Canada',kind,end,count),grid+f'?series=ca&metric={i}#calculator')
           for i,(name,kind) in enumerate(MIX.items(),1)]
    places = [(name,compare(data,name,TOTAL,end,count),grid+'?series='+key+'&source=supply#calculator')
              for key,name in REGIONS.items()]
    explanation = ''
    if delta:
        moves = [(v[2],name) for name,v,_ in mix if v[2] is not None and v[2]*delta>0]
        if moves:
            n, name = max(moves,key=lambda x:abs(x[0]))
            explanation = (f'{escape(name)} alone moved by {abs(n):,} MWh in the same direction as the national total. '
                           f'That equals {abs(n/delta):.1%} of the net change. Offsetting changes can put this percentage above 100%.')
    return summary, ('<p class="lead">'+summary+'</p><p>'+drivers(mix)+' '+drivers(places)+'</p><p>'+explanation+'</p>'
                     +ranking('Where did the electricity come from?',mix,now)
                     +ranking('Which provinces and territories generated it?',places,now))


def national(records, checked, grid):
    data = {}
    for kind, place, month, value, flag, *_ in records:
        if kind in (TOTAL,*MIX.values()):
            data.setdefault((place,kind),{})[month]=(value,flag)
    dates = sorted(data['Canada',TOTAL])
    keys = [TOTAL,*MIX.values()]
    def cells(m):
        return [data.get(('Canada',k),{}).get(m,(None,'')) for k in keys]
    feed = dict(label='Monthly generation by source', publisher='Statistics Canada',source=SOURCE,
                checked_at=checked, columns=[k+' (MWh)' for k in ['Generated',*MIX]],
                rows=[[m,[v for v,_ in cells(m)]] for m in dates],
                flags={m:[f for _,f in cells(m)] for m in dates},
                note='Canadian electricity production across all producers, including generation for their own use. Imports and exports affect how much is available here. Older categories differ. Gaps mean unreported values.')
    summary, recent = report(data,dates[-1],1,grid)
    _, year = report(data,dates[-1],12,grid)
    body = f'''<style>
    .grid-country .scroll{{overflow-x:auto}} .grid-country table{{display:table;width:100%;font-variant-numeric:tabular-nums}}
    .grid-country th,.grid-country td{{text-align:right;padding:.6rem;vertical-align:top}}
    .grid-country th:first-child{{text-align:left;min-width:10rem}}
    .grid-country .track{{display:block;background:#dae4df;height:.55rem;margin:.35rem 0}}
    .grid-country i{{display:block;height:100%;background:#12755f}}
    .grid-country small{{display:block}} .grid-country summary{{cursor:pointer;font-size:1.2rem;font-weight:bold;padding:1rem 0}}
    .grid-country .lead{{font-size:1.16rem}}
    @media(max-width:42rem){{
      .grid-country thead{{position:absolute;clip-path:inset(50%);height:1px;width:1px;overflow:hidden}}
      .grid-country table,.grid-country tbody,.grid-country tr,.grid-country th,.grid-country td{{display:block}}
      .grid-country tr{{padding:.65rem 0;border-bottom:1px solid #9aaba4}}
      .grid-country th,.grid-country td{{border:0;padding:.15rem 0}}
      .grid-country td::before{{float:left;margin-right:.5rem}}
      .grid-country td:nth-child(2)::before{{content:"Generated (MWh)"}}
      .grid-country td:nth-child(3)::before{{content:"Year earlier (MWh)"}}
      .grid-country td:nth-child(4)::before{{content:"Change"}}
    }}
    </style><div class="grid-country">
    <p>{link(grid+'?series=ca#calculator','Chart Canada since '+dates[0]+' or download CSV')} ·
    <a href="#year">Compare two 12-month periods</a> ·
    {link(grid+'records/nunavut/#shift','Nunavut’s jump')} · {link(grid+'records/northwest-territories/#shift','The Northwest Territories decline')}</p>
    <p>Open a source or region to see its history. Each bar shows its share of Canadian production.
    Changes compare the same calendar months a year apart. The largest changes use MWh so a small region doubling its output does not outweigh a much larger shift elsewhere.</p>
    <h2>Latest month</h2>{recent}
    <h2 id="year">Last 12 months compared with the previous 12</h2>{year}
    <p>{link(grid+'?series=ca&source=producers&metric=2#calculator','How much electricity does industry generate itself?')}</p>
    <h2>What counts?</h2><p>Generation includes electricity made by industry for its own use.
    A province can send power elsewhere or receive it. These shares describe production and cannot tell you what powered a particular home.
    Biomass is included once under combustible fuels. The national total comes directly from Statistics Canada.
    Rounding, revisions and unpublished values can affect sums. A dash means a required month was unavailable. Comparisons use complete pairs only.</p>
    <p>{link(SOURCE,'Statistics Canada table 25-10-0015-01')} · Checked {escape(checked[:10])}.
    Any bracketed letters are publisher flags. Regional supply charts use the separate electricity balance table and may have a different revision date.</p></div>'''
    return feed, ('canada','Canada · national comparison','Where does Canada’s electricity come from?',
                  'Compare the latest month and a full year by source, province and territory.',body), summary
