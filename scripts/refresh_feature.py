"""Read monthly all-producer series, preserving published aggregate categories."""
from feature_io import refresh, ROOT
import producers
import zipfile,io,csv
def collect(get,c,by_class=None):
    rows=[]
    with zipfile.ZipFile(get('grid.zip',c['inputs'][0])) as z:
        if by_class is not None:
            with io.TextIOWrapper(z.open('25100015.csv'),encoding='utf-8-sig') as source:
                by_class.update(producers.extract(csv.DictReader(source)))
        with io.TextIOWrapper(z.open('25100015.csv'),encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                if r['Class of electricity producer']!='Total all classes of electricity producer' or not r['VALUE']:continue
                if r['UOM']!='Megawatt hours' or r['SCALAR_FACTOR']!='units':raise ValueError('Unexpected generation units')
                rows.append([r['Type of electricity generation'],r['GEO'],r['REF_DATE'],int(r['VALUE']),r['STATUS']])
    totals={(r[1],r[2]):r[3] for r in rows if r[0]=='Total all types of electricity generation'}
    for row in rows:
        total=totals.get((row[1],row[2]))
        row.append(round(100*row[3]/total,2) if total else '')
    dates=[r[2] for r in rows]
    return sorted(rows,key=lambda r:(r[2],r[0].startswith('Total all types')),reverse=True),'Monthly generation '+min(dates)+'–'+max(dates)
if __name__=='__main__':
    by_class = {}
    refresh(lambda get,c:collect(get,c,by_class))
    producers.save(ROOT/'web/monthly-generation/producers.json',by_class)
