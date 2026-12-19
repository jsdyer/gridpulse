const zone = 'Europe/Paris';
const ymd = new Intl.DateTimeFormat('sv-SE', { timeZone:zone, dateStyle:'short' });
const hm = new Intl.DateTimeFormat('en-GB', { timeZone:zone, hour:'2-digit', minute:'2-digit' });
const clock = new Intl.DateTimeFormat('en-GB', {
  timeZone:zone, hour:'2-digit', minute:'2-digit', timeZoneName:'shortOffset'
});
const calendar = new Intl.DateTimeFormat('en-GB', { timeZone:zone, dateStyle:'long' });
export const localTime = at => hm.format(new Date(at));
export const localStamp = at => clock.format(new Date(at));
export const localDay = at => calendar.format(new Date(at));

const names = {
  BIOMASS:'Biomass', BIOENERGY:'Bioenergy', FOSSIL_GAS:'Gas', FOSSIL_HARD_COAL:'Coal',
  FOSSIL_OIL:'Oil', HYDRO:'Hydro', NUCLEAR:'Nuclear', PUMPING:'Pumping', SOLAR:'Solar',
  HYDRO_PUMPED_STORAGE:'Pumped storage', HYDRO_RUN_OF_RIVER_AND_POUNDAGE:'Run-of-river hydro',
  HYDRO_WATER_RESERVOIR:'Reservoir hydro', WASTE:'Waste', WIND_ONSHORE:'Onshore wind',
  WIND_OFFSHORE:'Offshore wind', TOTAL:'Reported total'
};
export const name = code => names[code] || code.replaceAll('_',' ').toLowerCase();

export function valid(sample) {
  if (!sample || !Number.isFinite(Date.parse(sample.captured))) return false;
  const {day, step, types, rows} = sample;
  if (!Array.isArray(types) || types.length > 48 || types.length !== new Set(types).size ||
      !types.includes('NUCLEAR') || !types.includes('SOLAR') ||
      !types.every(t => typeof t === 'string' && /^[A-Z][A-Z_0-9]{1,63}$/.test(t)) ||
      !Array.isArray(rows) || ![5,10,15,30,60].includes(step) ||
      ![1380,1440,1500].includes(rows.length*step)) return false;
  const start = Date.parse(rows[0]?.[0]), stop = start+rows.length*step*60000;
  if (!Number.isFinite(start) || ymd.format(start) !== day || ymd.format(stop-1) !== day ||
      localTime(start) !== '00:00' || localTime(stop) !== '00:00') return false;
  return rows.every((row,i) => Array.isArray(row) && row.length === 1+types.length &&
      Date.parse(row[0]) === start+i*step*60000 &&
      row.slice(1).every(n => n === null || (Number.isFinite(n) && Math.abs(n)<=150000))) &&
    types.every((_,i) => rows.filter(row=>row[i+1] !== null).length >= 0.95*rows.length);
}

export function pair(sample, first, second) {
  const a = sample.types.indexOf(first)+1, b = sample.types.indexOf(second)+1;
  if (a === b || !a || !b) throw new Error('Choose two distinct series.');
  return sample.rows.map(row => [row[0], row[a], row[b]]);
}

export function peak(rows, index) {
  let best = null;
  rows.forEach((row,i) => {
    if (Number.isFinite(row[index]) && (best === null || row[index] > rows[best][index])) best = i;
  });
  return best;
}
