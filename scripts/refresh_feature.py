"""Read monthly all-producer series, preserving published aggregate categories."""
from feature_io import refresh, ROOT
import producers
import csv
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import zipfile

def collect(get, c, by_class=None, previous=()):
    rows=[]
    seen=set()
    with zipfile.ZipFile(get('grid.zip',c['inputs'][0])) as z:
        if by_class is not None:
            with io.TextIOWrapper(z.open('25100015.csv'),encoding='utf-8-sig') as source:
                by_class.update(producers.extract(csv.DictReader(source)))
        with io.TextIOWrapper(z.open('25100015.csv'),encoding='utf-8-sig') as f:
            for r in csv.DictReader(f):
                if r['Class of electricity producer'] != producers.CLASSES[0]:
                    continue
                key = (r['Type of electricity generation'], r['GEO'], r['REF_DATE'])
                if key in seen:
                    raise ValueError(f'Duplicate monthly generation series: {key}')
                seen.add(key)
                if not r['VALUE']:
                    continue
                if r['UOM']!='Megawatt hours' or r['SCALAR_FACTOR']!='units':raise ValueError('Unexpected generation units')
                rows.append([r['Type of electricity generation'],r['GEO'],r['REF_DATE'],int(r['VALUE']),r['STATUS']])
    # A published blank can replace an estimate. A missing source row
    # altogether needs review before replacing an earlier observation.
    for row in previous:
        if tuple(row[:3]) not in seen:
            raise ValueError(f'Missing monthly generation series: {row[:3]}')
    totals={(r[1],r[2]):r[3] for r in rows if r[0]=='Total all types of electricity generation'}
    for row in rows:
        total=totals.get((row[1],row[2]))
        row.append(round(100*row[3]/total,2) if total else '')
    dates=[r[2] for r in rows]
    return sorted(rows,key=lambda r:(r[2],r[0].startswith('Total all types')),reverse=True),'Monthly generation '+min(dates)+'–'+max(dates)

def run(root=ROOT):
    # The workflow can continue after this collector fails. Prepare both views
    # from one download before replacing any files eligible for publication.
    route = json.loads((root / 'feature.json').read_text())['route']
    folder = root / 'web' / route
    previous_file = folder / 'records.json'
    previous = json.loads(previous_file.read_text())['rows'] if previous_file.exists() else []
    with TemporaryDirectory(dir=root) as work:
        stage = Path(work)
        target = stage / 'web' / route
        target.mkdir(parents=True)
        (stage / 'scripts').mkdir()
        for name in ('feature.json', 'scripts/feature.html'):
            shutil.copyfile(root / name, stage / name)
        if (folder / 'producers.json').exists():
            shutil.copyfile(folder / 'producers.json', target / 'producers.json')
        by_class = {}
        refresh(lambda get, cfg: collect(get, cfg, by_class, previous), root=stage)
        producers.save(target / 'producers.json', by_class)
        folder.mkdir(parents=True, exist_ok=True)
        for name in ('records.json', 'producers.json', 'index.html', 'status.json'):
            (target / name).replace(folder / name)


if __name__ == '__main__':
    run()
