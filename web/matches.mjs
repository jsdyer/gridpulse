// Alignment stays on one publisher's clock, in one measurement and one unit.
// Never turn a snapshot series into an hourly or monthly time series.
export function grouping(data, feed) {
  const label = data.rows[0]?.[0] ?? "";
  if (/^\d{4}-\d\d$/.test(label)) return "year";
  if (label.includes(" HE ") || ["hourly","intertie"].includes(feed)) return "day";
  return null;
}

export function shifted(day, days) {
  const stamp = Date.parse(day+"T00:00:00Z");
  if (!Number.isFinite(stamp)) return "";
  return new Date(stamp+days*86400000).toISOString().slice(0,10);
}

export function slot(when) {
  if (when.length === 7) return when.slice(5);
  if (when.includes(" HE ")) return when.slice(11);
  return when.slice(11,16);
}

// If a clock repeats, neither reading has a unique counterpart. Leave both out.
function uniqueSlots(rows) {
  const slots = new Map();
  for (const row of rows) {
    const key = slot(row[0]);
    slots.set(key, slots.has(key) ? null : row);
  }
  return slots;
}

export function comparePeriods(rows, reference, metric) {
  const a = uniqueSlots(rows), b = uniqueSlots(reference);
  let widest, count = 0, repeated = 0;
  const pairs = rows.map(([when,values], index) => {
    const key = slot(when);
    if (a.get(key) === null || b.get(key) === null) { repeated++; return null; }
    const other = b.get(key);
    if (!other) return null;
    const first = values[metric], second = other[1][metric];
    if (!Number.isFinite(first) || !Number.isFinite(second)) return null;
    ++count;
    const pair = {index, key, when, against:other[0], first, second, delta:first-second};
    if (!widest || Math.abs(pair.delta)>Math.abs(widest.delta)) widest = pair;
    return pair;
  });
  return {pairs, count, widest, repeated, referenceCount:reference.length};
}

// A partial most recent day (e.g. HE 01 only) makes a poor starting example.
export function completeDay(rows, metric) {
  const counts = new Map();
  for (let i=rows.length-1; i>=0; --i) {
    const [label, values] = rows[i];
    if (!Number.isFinite(values[metric])) continue;
    const key = label.slice(0,10);
    if (!counts.has(key)) counts.set(key,new Set());
    const seen = counts.get(key);
    seen.add(slot(label));
    if (seen.size===24) return key;
  }
  return "";
}
