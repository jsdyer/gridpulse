/** The UTC date keys sort chronologically. Availability is the intersection for two places. */
export function availableDays(first, second) {
  return Object.keys(first).filter(day => !second || Object.hasOwn(second, day)).sort();
}

export function closestDay(days, target) {
  if (!days.length) return null;
  if (!target || !/^\d{4}-\d\d-\d\d$/.test(target) || !Number.isFinite(Date.parse(target))) return days.at(-1);
  if (days.includes(target)) return target;
  const distance = day => Math.abs(Date.parse(day) - Date.parse(target));
  return days.reduce((best, day) => distance(day) < distance(best) ? day : best);
}

export function readings(record, day, relative) {
  const mw = record.days[day];
  if (!Array.isArray(mw) || mw.length !== 24 || !mw.every(n => Number.isFinite(n) && n > 0)) {
    throw new Error('A full day of hourly readings is required.');
  }
  const peak = Math.max(...mw);
  return {mw, peak, peakHour: mw.indexOf(peak), values: relative ? mw.map(n => n * 100 / peak) : mw};
}
