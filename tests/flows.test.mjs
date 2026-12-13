import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {csv,hourDays,hourly,monthYears,monthly,stats} from '../web/flows/model.mjs';

test('signs are from the viewpoint of New Brunswick, with independent groups and no zero fills',()=>{
  const f=hourly([20,19,10,-2,-10,5,-1]);
  assert.equal(f.provinces,-2);assert.equal(f.us,4);assert.equal(f.net,2);
  const partial=hourly([20,19,10,0,null,5,-5]);
  assert.equal(partial.provinces,null);assert.equal(partial.us,0);assert.equal(partial.net,null);
});

test('separate repeated hours, skip spring clock changes, preserve an absent reading',()=>{
  const days=hourDays(['2025-03-09T01:00-04:00','2025-03-09T03:00-03:00',
    '2025-09-30T22:00-03:00','2025-10-01T00:00-03:00',
    '2025-11-02T01:00-03:00','2025-11-02T01:00-04:00'].map(t=>[t,[100,90,1,2,3,4,5]]));
  assert.equal(days.get('2025-03-09').length,2);
  assert.equal(days.get('2025-09-30')[1].stamp,'2025-09-30T23:00-03:00');
  assert.equal(days.get('2025-09-30')[1].net,null);
  assert.equal(days.get('2025-11-02').length,2);
  assert.match(csv(days.get('2025-11-02'),true),/-04:00,100,3,1,2,5,4,9,6,15/);
});

test('monthly net energy excludes missing and invalid delivery values',()=>{
  const d={history:{bc:{m:{'Total receipts':[50],'Total generation':[500]}}},
    exchanges:{bc:{m:{'Receipts from other provinces':[20],'Deliveries to other provinces':[75],
      'Deliveries to the United States':[90]}}}};
  const pair=monthly(d,'bc','m');
  assert.deepEqual(pair,{generation:500,total:50,from:20,to:75,usIn:30,usOut:90,us:60,provinces:55});
  d.exchanges.bc.m['Deliveries to other provinces'][0]=-4;
  assert.equal(monthly(d,'bc','m').provinces,null);
  d.exchanges.bc.m['Receipts from other provinces'][0]=null;
  assert.equal(monthly(d,'bc','m').us,null);
  assert.equal(monthly(d,'yt','m').us,null);
});

test('archive replay keeps gaps and territory coverage distinct',()=>{
  const raw=JSON.parse(readFileSync(new URL('../web/data/atlantic/balance.json',import.meta.url)));
  const years=monthYears(raw), months=years.get('2025');
  assert.equal(months.length,12);
  assert.ok(months.every(f=>f.nu.generation>0&&f.nu.us===null&&f.pe.us===null));
  assert.equal(csv(months,false).split('\r\n').length,158);
  const nb=JSON.parse(gunzipSync(readFileSync(new URL('../web/data/regional/nb.json.gz',import.meta.url))));
  const hourlySeries=hourDays(nb.rows);
  assert.equal(hourlySeries.get('2025-11-02').length,25);
  assert.equal(hourlySeries.get('2025-03-09').length,23);
});
test('no reversal across an absent point',()=>{
  assert.deepEqual(stats([1,null,-4,-3,2,0,-1]),{low:2,high:4,changes:[4],samples:6});
  assert.equal(stats([null,null]).high,undefined);
});
