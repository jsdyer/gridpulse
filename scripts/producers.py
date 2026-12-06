"""Retain utility and industry output separately from the generation technology table."""
from datetime import datetime, timezone
from html import escape
import json
from atlantic_power import REGIONS
from national import SOURCE, TOTAL
from result_pages import link, table

PLACES = {'ca':'Canada', **REGIONS}
CLASSES = ['Total all classes of electricity producer','Electricity producers, electric utilities',
           'Electricity producers, industries']
NOTE = ('A utility generates electricity as part of the electric power industry. Other industries can also generate power, '
        'for example at a mine with its own generators. These figures classify who made the electricity. '
        'They do not measure how much households bought or how much industry consumed.')


def extract(reader):
    keys = {name:key for key,name in PLACES.items()}
    output = {key:{} for key in PLACES}
    for r in reader:
        if r['Type of electricity generation'] != TOTAL or r['GEO'] not in keys:
            continue
        kind = r['Class of electricity producer']
        if kind not in CLASSES:
            continue
        if (r['UOM'], r['SCALAR_FACTOR']) != ('Megawatt hours','units'):
            raise ValueError('Unexpected producer units')
        row = output[keys[r['GEO']]].setdefault(r['REF_DATE'],[None]*3)
        i = CLASSES.index(kind)
        if row[i] is not None:
            raise ValueError('Duplicate producer cell')
        row[i] = [int(r['VALUE']) if r['VALUE'] else None,r['STATUS']]
    # Some categories have no row in early years (e.g. PEI industry).
    for series in output.values():
        for row in series.values():
            if row[0] is None:
                raise ValueError('Missing all-producer row')
            for i, cell in enumerate(row):
                if cell is None:
                    row[i] = [None, '']
    return output


def save(path, output):
    latest = max(output['ca'])
    for key, series in output.items():
        if latest not in series or len(series)<12 or any(None in row for row in series.values()):
            raise ValueError('Incomplete producer series for '+key)
    if path.exists():
        previous = json.loads(path.read_text())['history']
        if any(set(previous[k])-set(output[k]) for k in previous):
            raise ValueError('Producer refresh would drop saved months')
    payload = dict(checked_at=datetime.now(timezone.utc).isoformat(timespec='seconds'),
                   columns=CLASSES,history=output)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(payload,separators=(',',':'))+'\n')
    tmp.replace(path)


def feed(snapshot,key):
    rows = sorted(snapshot['history'][key].items())
    return dict(label='Who generated it? Utilities and industry',publisher='Statistics Canada',
                source=SOURCE,checked_at=snapshot['checked_at'],note=NOTE,
                columns=['All producers (MWh)','Utilities (MWh)','Other industries (MWh)'],
                rows=[[m,[v for v,_ in cells]] for m,cells in rows],
                flags={m:[flag for _,flag in cells] for m,cells in rows})


def northern(snapshot,key,grid):
    nu = key=='nu'
    dates = (['2023-10','2024-09','2024-10','2025-10','2026-09'] if nu else
             ['2025-09','2026-03','2026-04','2026-07','2026-08','2026-09'])
    headline = 'Why did reported generation jump in October 2024?' if nu else 'Why did generation fall in 2026?'
    other = 'northwest-territories' if nu else 'nunavut'
    explanation = (
        'Compare October with the previous October to allow for the usual autumn rise. Almost the entire increase appears under industrial producers. Utility output barely changed. '
        'The industrial series jumps abruptly from September to October 2024. The table does not identify a plant or say whether production, survey coverage or reporting changed. A new entry in the figures cannot establish that a generator started that month.'
        if nu else
        'Compare September 2026 with September 2025. Industrial generation fell sharply in stages while utilities made almost as much as a year earlier. '
        'The generation breakdown also shows hydro output rose over those two Septembers. Most of the lost output was fuel powered. The territory totals do not identify individual sites.')
    context = (
        'There is a reason to suspect coverage matters. '+link('https://www.agnicoeagle.com/files/doc_financials/annual/2023/Agnico_Eagle_2024_AIF_FINAL.pdf#page=43','Agnico Eagle’s 2023 filing')+
        ' already described mine generation. In the November 2026 edition, the monthly series sums to 384,075 MWh for 2025, while the separate '+
        link('https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=2510002001','annual survey')+
        ' gives a preliminary 590,226 MWh. Keep the two series separate. Only the survey publisher could confirm which reporting changes, if any, affected October.'
        if nu else
        'The timing fits two mine changes. '+link('https://www.riotinto.com/news/releases/2026/rio-tintos-diavik-diamond-mine-delivers-its-final-production','Diavik ended production in March')+
        '. Later in the summer '+link('https://www.gov.nt.ca/en/newsroom/gnwt-assumes-responsibility-ekati-mine-company-enters-receivership','Ekati moved into care and maintenance')+
        '. These are plausible contributors. The survey cannot tell us how many MWh to assign to each mine.')
    rows = [[m,*[('—' if v is None else f'{v:,}')+(' ['+f+']' if f else '')
                 for v,f in snapshot['history'][key][m]]] for m in dates]
    target = grid+'?series='+key+'&source=producers&metric=2#calculator'
    return ('<h2 id="shift">'+headline+'</h2><p>'+explanation+'</p><p>'+context+'</p><p>'+NOTE+'</p>'
            +'<div style="overflow-x:auto">'+table('Selected months · megawatt hours',
              ['Month','All producers','Utilities','Other industries'],rows)+'</div>'
            +'<p>'+link(target,'Chart industrial generation and inspect each month')+' · '
            +link(grid+'records/'+other+'/#shift','Compare '+('the Northwest Territories' if nu else 'Nunavut'))+' · '
            +link(grid+'records/canada/','Canada overall')+'</p><p>'
            +link(SOURCE,'Statistics Canada 25-10-0015-01')+' · Select all generation types combined and split by class of producer. Checked '
            +escape(snapshot['checked_at'][:10])+'. Published figures can be revised.</p>')
