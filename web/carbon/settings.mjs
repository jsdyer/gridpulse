// Defaults only. The date's published region IDs, names and fuels drive the menus.
export const settings = {
  example: '2026-12-10', pair: [16, 13], start: 36, kWh: 10, slots: 4,
  shortcuts: [
    { label: 'Wash · 1 kWh in 1 hr', kWh: 1, slots: 2 },
    { label: 'Charge · 10 kWh in 2 hrs', kWh: 10, slots: 4 },
    { label: 'Heat · 6 kWh in 3 hrs', kWh: 6, slots: 6 }
  ],
  requestTimeout: 20000,
  keptDays: 5, reuseMinutes: 5
};
