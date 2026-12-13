// Keep comparable periods exact. In particular never compare a year to date with a full year.
export function reading(months, period, fuel) {
  const stamps = period.length === 4
    ? Array.from({length: 12}, (_, i) => period + '-' + String(i + 1).padStart(2, '0')) : [period];
  const components = fuel === 'both' ? ['wind', 'solar'] : [fuel];
  let source = 0, total = 0;
  for (const stamp of stamps) {
    const row = months[stamp];
    if (!row || !Number.isFinite(row.total) || row.total <= 0) return null;
    let subtotal = 0;
    for (const key of components) {
      if (!Number.isFinite(row[key]) || row[key] < 0) return null;
      subtotal += row[key];
    }
    if (subtotal > row.total) return null;
    source += subtotal;
    total += row.total;
  }
  return {gwh: source / 1000, total: total / 1000, share: 100 * source / total};
}

export function years(groups) {
  return [...new Set(groups.flatMap(g => Object.keys(g.months).map(d => d.slice(0, 4))))].sort();
}

export function periods(groups, range, fuel) {
  const stamps = range === 'years' ? years(groups) :
    Array.from({length: 12}, (_, i) => range + '-' + String(i + 1).padStart(2, '0'));
  return stamps.map(stamp => ({stamp, values: groups.map(g => reading(g.months, stamp, fuel))}))
    .filter(row => row.values.some(Boolean));
}

export function pick(rows, stamp) {
  return rows.find(row => row.stamp === stamp) ?? rows.findLast(row => row.values.every(Boolean))
    ?? rows.findLast(row => row.values[0]) ?? rows.at(-1);
}

export function lastYear(stamp) {
  return String(Number(stamp.slice(0, 4)) - 1) + stamp.slice(4);
}

export function gap(values, unit) {
  if (values.some(v => v === null)) return null;
  const series = values.map(v => v[unit]);
  const top = Math.max(...series), bottom = Math.min(...series);
  return {top: series.indexOf(top), bottom: series.indexOf(bottom), delta: top - bottom};
}

export function comparable(code, stamp, domestic) {
  if (code === 'dk') return stamp.length === 4
    ? !['2026', '2027'].includes(stamp)
    : stamp < '2026-09' || stamp >= '2027-09';
  return !domestic
    || !stamp.startsWith('2016');
}
