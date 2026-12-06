import { test } from 'node:test';
import assert from 'node:assert/strict';
import { bill, example } from '../web/transmission/rates.mjs';

test('moving the same furnace energy changes only network demand', () => {
  for (const [time, network, total] of [[16,20000,217800],[10,17000,198630],[0,5000,121950]]) {
    const result = bill({...example,time});
    assert.equal(result.energy,3615);
    assert.deepEqual(result.demands,{network,line:20000,transformer:20000});
    assert.equal(result.total,total);
  }
});

test('clock boundary, coincident demand floor and applicability', () => {
  for (const time of [7,18]) assert.equal(bill({...example,time}).floor,17000);
  for (const time of [6,19]) assert.equal(bill({...example,time}).floor,4250);
  const result = bill({...example,time:10,base:25,extra:1,transformer:false,line:false});
  assert.deepEqual(result.charges,{network:159750,line:0,transformer:0});
  assert.equal(bill({...example,base:0,extra:0}).total,0);
  assert.equal(bill({...example,time:10,base:0,extra:0.001}).floor,0.85);
  assert.throws(() => bill({...example,base:-1}), RangeError);
});
