const printed = new Intl.NumberFormat('en-CA');
const regionsAt = (rows,month) => [...new Set(rows.filter(r => r[2]===month && r[1] !== 'Canada').map(r=>r[1]))].sort();

export function comparison(rows, month, a, b) {
  const series = new Map();
  for (const [label,region,period,mwh,flag,share] of rows) {
    if (period!==month || (region!==a && region!==b)) continue;
    if (!series.has(label)) series.set(label,new Map());
    series.get(label).set(region,[printed.format(mwh)+(flag?' ['+flag+']':''),share===''?'—':share+'%']);
  }
  const labels = [...series.keys()].sort((x,y)=>Number(y.startsWith('Total all types'))-Number(x.startsWith('Total all types')) || x.localeCompare(y));
  return {head:['Generation series',a+' · MWh',a+' · share',b+' · MWh',b+' · share'],
    body:labels.map(label=>[label,...(series.get(label).get(a)||['—','—']),...(series.get(label).get(b)||['—','—'])])};
}

export function setup(data, ui) {
  const rows=data.rows, months=[...new Set(rows.map(r=>r[2]))].sort().reverse();
  ui.options('period',months,ui.param('period') || months[0]);
  function updateRegions(init) {
    const regions=regionsAt(rows,ui.val('period'));
    ui.pair(regions,init ? ui.param('a') || 'British Columbia' : ui.val('a'),init ? ui.param('b') || 'Quebec' : ui.val('b'));
  }
  function draw(save) {
    const month=ui.val('period'),a=ui.val('a'),b=ui.val('b');
    ui.show(comparison(rows,month,a,b),a+' and '+b+' in '+month);
    if (save) ui.save(['period','a','b']);
  }
  ui.change('period',()=>{updateRegions(false);draw(true);});
  for (const which of ['a','b']) ui.change(which,()=>{ui.separate(which);draw(true);});
  updateRegions(true);
  draw(false);
}
