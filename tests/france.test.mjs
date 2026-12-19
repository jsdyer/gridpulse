import test from 'node:test';
import assert from 'node:assert/strict';
import {valid, localStamp, pair, peak} from '../web/france/series.mjs';

function sample(first = '2026-12-17T23:00Z', day = '2026-12-18', n = 96) {
  return {
    captured:'2026-12-19T06:30Z', day, step:15, types:['NUCLEAR','SOLAR','EXTRA_FUEL'],
    rows:Array.from({length:n},(_,i) =>
      [new Date(Date.parse(first) + i*900000).toISOString(), 50000, i === 41 ? null : i, i < 3 ? -5 : 0])
  };
}

test('Paris dates account for the repeated and skipped hours', () => {
  const autumn = sample('2026-10-24T22:00Z','2026-10-25',100);
  assert.equal(valid(autumn),true);
  assert.notEqual(localStamp(autumn.rows[8][0]),localStamp(autumn.rows[12][0]));
  assert.equal(valid(sample('2026-03-28T23:00Z','2026-03-29',92)),true);
  autumn.rows.pop();
  assert.equal(valid(autumn),false);
});

test('additional series, signed values and missing points stay distinct', () => {
  const data = sample();
  assert.equal(valid(data),true);
  const series = pair(data,'SOLAR','EXTRA_FUEL');
  assert.deepEqual(series[41].slice(1),[null,0]);
  assert.deepEqual(series[0].slice(1),[0,-5]);
  assert.equal(peak(series,2),3);
  assert.equal(peak(series,1),95);
  assert.throws(()=>pair(data,'SOLAR','SOLAR'));
  data.rows[3][0] = data.rows[4][0];
  assert.equal(valid(data),false);
  assert.equal(valid(null),false);
  assert.equal(valid({...sample(), day:'2026-12-15'}),false);
  assert.equal(valid({...sample(), types:['NUCLEAR','SOLAR','SOLAR']}),false);
});
