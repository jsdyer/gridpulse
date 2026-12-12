// UTC keeps each day at 48 slots through both British clock changes.
export const DAY = 48;
export function validDate(date) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return false;
  const ms = Date.parse(date + 'T00:00:00Z');
  return Number.isFinite(ms) && new Date(ms).toISOString().slice(0,10)===date;
}
export function apiURL(date) {
  if (!validDate(date)) throw Error('Choose a valid calendar date.');
  const end = new Date(Date.parse(date+'T00:00Z') + 86400000).toISOString().slice(0,10);
  return 'https://api.carbonintensity.org.uk/regional/intensity/'+date+'T00:00Z/'+end+'T00:00Z';
}
const pad = value => String(value).padStart(2,'0');
export const clock = slot => pad(Math.floor(slot/2))+':'+(slot%2 ? '30' : '00');
export const period = (slot, count) => clock(slot)+'–'+clock(slot+count);
export function normalize(json, date, checked) {
  if (!validDate(date) || !Array.isArray(json?.data)) throw Error('No regional readings returned for this date.');
  const regions = new Map();
  const midnight = Date.parse(date+'T00:00Z');
  for (const row of json.data) {
    if (!Array.isArray(row?.regions)) continue;
    const start = Date.parse(row.from);
    const slot = (start-midnight)/1800000;
    // NESO also returns the previous day's interval ending at midnight.
    if (!Number.isInteger(slot) || slot<0 || slot>=DAY || Date.parse(row.to)-start!==1800000) continue;
    for (const reg of row.regions) {
      const id = reg?.regionid, value = reg?.intensity?.forecast;
      if (!Number.isSafeInteger(id) || id<=0 || typeof reg.shortname !== 'string' ||
          !reg.shortname.trim() || !Number.isFinite(value) || value<0) continue;
      if (!regions.has(id)) regions.set(id,{id,name:reg.shortname,slots:Array(DAY).fill(null)});
      const entry = regions.get(id);
      if (entry.slots[slot]) throw Error('Overlapping readings for one area. Try another date.');
      const mix = Object.create(null);
      if (Array.isArray(reg.generationmix)) {
        for (const m of reg.generationmix) {
          if (typeof m?.fuel==='string' && /^[a-z][a-z0-9 -]*$/i.test(m.fuel) &&
              Number.isFinite(m.perc) && m.perc>=0 && m.perc<=100) mix[m.fuel]=m.perc;
        }
      }
      entry.slots[slot]={value,mix};
    }
  }
  if (regions.size<2) throw Error('Too few areas with a forecast. Try a recent day or the saved example.');
  return {date, checked, regions:[...regions.values()].sort((a,b)=>a.id-b.id)};
}

// A run divides kWh equally across consecutive, complete half-hours.
// Each result is in grams CO₂. An absent value is never a zero.
export function estimate(area, start, count, kWh) {
  if (!Number.isInteger(start) || start<0 || !Number.isInteger(count) || count<=0 ||
      start+count>DAY || !Number.isFinite(kWh) || kWh<=0) return null;
  const rows = area.slots.slice(start,start+count);
  if (rows.length!==count || rows.some(row=>!Number.isFinite(row?.value))) return null;
  const mean=rows.reduce((total,r)=>total+r.value,0)/count;
  return {mean, grams:mean*kWh, start};
}
export function compare(pair,count,kWh) {
  const windows=[];
  for (let slot=0;slot<=DAY-count;slot++) {
    const both=pair.map(area=>estimate(area,slot,count,kWh));
    if (both.every(Boolean)) windows.push(both);
  }
  const best=pair.map((_,i)=>windows.reduce((low,w)=>!low || w[i].mean<low.mean?w[i]:low,null));
  return {windows,best};
}
export function mixRows(pair,slot) {
  const mixes=pair.map(r=>r.slots[slot]?.mix || {});
  return [...new Set(mixes.flatMap(Object.keys))].map(fuel=>({
    fuel,shares:mixes.map(m=>Object.hasOwn(m,fuel)?m[fuel]:null)
  })).sort((a,b)=>Math.max(...b.shares)-Math.max(...a.shares));
}
export function choices(data,params,defaults) {
  const byID = (id,except) => data.regions.find(area=>area.id===Number(id) && area!==except);
  const first = byID(params.get('a')) || byID(defaults.pair[0]) || data.regions[0];
  const second = byID(params.get('b'),first) || byID(defaults.pair[1],first) || data.regions.find(a=>a!==first);
  const slots=Number(params.get('slots')), start=Number(params.get('start')), power=Number(params.get('energy'));
  return {
    pair:[first,second],
    count:Number.isInteger(slots)&&slots>=1&&slots<=DAY?slots:defaults.slots,
    start:params.has('start')&&Number.isInteger(start)&&start>=0&&start<DAY?start:defaults.start,
    kWh:Number.isFinite(power)&&power>0?power:defaults.kWh
  };
}
