import {test} from 'node:test';
import assert from 'node:assert/strict';
import {availableDays, closestDay, readings} from '../web/market-data/load-model.mjs';

test('only overlapping UTC days are available for a two-place comparison', () => {
  const days = availableDays({'2026-11-20':[], '2026-11-18':[], '2026-11-15':[]}, {'2026-11-15':[], '2026-11-20':[]});
  assert.deepEqual(days, ['2026-11-15', '2026-11-20']);
  assert.equal(closestDay(days), '2026-11-20');
  assert.equal(closestDay(days, '2026-11-17'), '2026-11-15');
  assert.equal(closestDay([], '2026-11-17'), null);
});

test('relative curves preserve original megawatts and identify the first peak', () => {
  const hours = Array(24).fill(100);
  hours[15] = hours[18] = 200;
  const result = readings({days:{example:hours}}, 'example', true);
  assert.equal(result.peakHour, 15);
  assert.equal(result.values[0], 50);
  assert.equal(result.mw[0], 100);
  assert.throws(() => readings({days:{example:[0]}}, 'example', false));
});
