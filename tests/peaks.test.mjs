import test from 'node:test';
import assert from 'node:assert/strict';
import {bill,denominator} from '../web/transmission/peak-model.mjs';

test('Five adjusted system totals and four monthly bills',()=>{
  assert.equal(denominator,(23845600+24116452+24600740+24897773+24856712)/1000);
  assert.equal(bill(20,15,0).total,174554283);
  assert.deepEqual(bill(20,15,5),{
    moved:75,used:25,factor:'0.00020439',
    monthly:[9413181,9947661,12498653,11779609],total:43639104
  });
  assert.equal(bill(20,15,1).used,85);
  assert.equal(bill(20,20,5).total,0);
  assert.equal(bill(0,0,0).total,0);
});
test('Reject impossible examples',()=>{
  for(const args of [[20,21,1],[-1,0,0],[10,NaN,0],[20,0,6],[20,0,.5]])
    assert.equal(bill(...args),null);
});
