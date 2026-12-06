// OEB EB-2025-0232, Schedule B PTS. Integer cents per kW each month.
export const order = { year: 2026, network: 639, line: 103, transformer: 347, percent: 85 };
export const example = { base: 5, extra: 15, time: 16, line: true, transformer: true };

// One delivery point. Only the selected Tuesday hour differs from steady load.
// Retain fractional cents until display (the 85% test can yield fractional kW).
export function bill({ base, extra, time, line, transformer }) {
  if (![base, extra].every(x => Number.isFinite(x) && x >= 0) ||
      !Number.isInteger(time) || time < 0 || time > 23) throw new RangeError('Invalid demand or hour');
  const steady = Math.round(base * 1000);
  const added = Math.round(extra * 1000);
  const peak = steady + added;
  const coincident = time === 16 ? peak : steady;
  const daytime = time >= 7 && time < 19 ? peak : steady;
  const floor = daytime * order.percent / 100;
  const network = Math.max(coincident, floor);
  const demands = { network, line: line ? peak : 0, transformer: transformer ? peak : 0 };
  const charges = Object.fromEntries(Object.entries(demands).map(([key, kw]) => [key, kw * order[key] / 100]));
  return { peak, coincident, daytime, floor, demands, charges, energy: (720 * steady + added) / 1000,
    total: charges.network + charges.line + charges.transformer };
}
