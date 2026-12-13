import test from 'node:test';
import assert from 'node:assert/strict';
import {closestWind, windCSV, comparable, gap, lastYear, periods, pick, reading, years} from '../web/generation-mix/mix.mjs';

const months = Object.fromEntries(Array.from({length:12}, (_, i) =>
  ['2025-' + String(i + 1).padStart(2, '0'), {wind:1000, solar:0, total:i === 0 ? 13000 : 1000}]));

test('Annual share uses summed generation and requires all twelve paired observations', () => {
  assert.deepEqual(reading(months, '2025', 'both'), {gwh:12, total:24, share:50});
  const changed = structuredClone(months);
  changed['2025-04'].wind = null;
  assert.equal(reading(changed, '2025', 'both'), null);
  assert.equal(reading(changed, '2025', 'wind'), null);
  assert.equal(reading(changed, '2025', 'solar').share, 0);
  changed['2025-04'].wind = 1100;
  assert.equal(reading(changed, '2025', 'wind'), null);
});

test('Default is latest comparable period, later readings stay selectable, new years appear', () => {
  const extended = {...months, '2027-03':months['2025-01']};
  const partial = {'2025-04':months['2025-04']};
  const groups = [months, extended, partial].map(months => ({months}));
  assert.deepEqual(years(groups), ['2025', '2027']);
  const rows = periods(groups, '2025', 'wind');
  assert.equal(rows.length, 12);
  assert.equal(pick(rows).stamp, '2025-04');
  assert.equal(pick(rows, '2025-11').stamp, '2025-11');
  assert.equal(gap(rows.at(-1).values, 'share'), null);
  assert.equal(periods(groups, 'years', 'wind').length, 1);
  assert.equal(lastYear('2027-03'), '2026-03');
  assert.equal(lastYear('2027'), '2026');
});

test('The comparison is based on the chosen measure', () => {
  const a = [{share:10, gwh:1}, {share:20, gwh:3}, {share:1, gwh:70}];
  assert.deepEqual(gap(a, 'share'), {top:1, bottom:2, delta:19});
  assert.deepEqual(gap(a, 'gwh'), {top:2, bottom:0, delta:69});
});

test('Do not compare across survey and settlement breaks', () => {
  assert.equal(comparable('ca', '2016-01', true), false);
  assert.equal(comparable('dk', '2016', false), true);
  assert.equal(comparable('dk', '2026-08', false), true);
  assert.equal(comparable('dk', '2026-09', false), false);
  assert.equal(comparable('dk', '2027-08', false), false);
  assert.equal(comparable('dk', '2027-09', false), true);
  assert.equal(comparable('dk', '2027', false), false);
});

test('Wind locations use the right denominator and stay blank where no breakdown exists', () => {
  const abroad = {months:{'2025-01':{onshore:1000, offshore:3000, wind:4000, total:5000}}};
  const groups = [{months}, abroad, abroad];
  const fields = ['wind', 'onshore', 'offshore'];
  const rows = periods(groups, '2025', fields);
  assert.equal(rows[0].values[0].gwh, 1);
  assert.equal(rows[0].values[1].share, 20);
  assert.equal(rows[0].values[2].share, 60);
  assert.equal(rows[1].values[1], null);
  assert.equal(reading(months,'2025-01','offshore'), null);
  assert.equal(periods(groups, 'years', fields)[0].values[2], null);
});

test('Rank available regions by the metric selected, including zero, extensions and ties', () => {
  const sample = (name, wind, total) => ({name, months:{'2025-01':{wind, total}}});
  const regions = {a:sample('A', 2000, 8000), b:sample('B', 1000, 10000),
    x:sample('X', null, 5), z:sample('Zero', 0, 1000)};
  const target = {share:25, gwh:1};
  const rank = unit => closestWind(regions, '2025-01', target, unit);
  assert.equal(rank('share').matches[0].code,'a');
  assert.equal(rank('gwh').matches[0].code,'b');
  assert.equal(rank('gwh').count,3);
  regions.c = sample('C', 1000, 4000);
  assert.deepEqual(rank('share').matches.map(m => m.code), ['a','c']);
  assert.equal(closestWind(regions,'2025-01',{share:0},'share').matches[0].code, 'z');
  assert.equal(closestWind(regions, '2025-02', target, 'share'), null);
  assert.equal(closestWind(regions, '2025-01', null, 'gwh'), null);
});

test('Wind export labels the source and preserves missing and zero values separately', () => {
  const groups = [{publisher:'Statistics Canada', checked:'2026-02-01'}, {
    publisher:'Energinet', editions:{'2025':{checked:'2026-01-01'}}}];
  const csv = windCSV([{stamp:'2025-02',values:[{share:0,gwh:0,total:1}, null]}],
    ['Province "A"', 'Grid at sea'], groups);
  assert.match(csv, /"Province ""A""","0","1","0"/);
  assert.ok(csv.includes('"Grid at sea","","","","Aggregated by CoolCode from Energinet"'));
  assert.ok(csv.includes('2026-01-01'));
  assert.ok(csv.includes('creativecommons.org/licenses/by/4.0/'));
});
