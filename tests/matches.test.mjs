import test from "node:test";
import assert from "node:assert/strict";
import {comparePeriods, completeDay, grouping, shifted, slot} from "../web/matches.mjs";
const hour = (date,hour,value) => [date+" HE "+String(hour).padStart(2,"0"),[value]];

test("Clock alignment respects HE 24 and missing readings",()=>{
  const now=[hour("2026-01-01",1,48),hour("2026-01-01",2,0),hour("2026-01-01",24,14)];
  const past=[hour("2025-12-31",1,null),hour("2025-12-31",24,-2),hour("2025-12-31",2,8)];
  const result=comparePeriods(now,past,0);
  assert.equal(result.count,2);
  assert.equal(result.pairs[0],null);
  assert.equal(result.pairs[1].delta,-8);
  assert.equal(result.widest.index,2);
  assert.equal(result.widest.key,"HE 24");
  assert.equal(result.widest.delta,16);
});
test("Repeated wall-clock hours are excluded on either side",()=>{
  const regular=[["2025-11-01T01:00-03:00",[7]],["2025-11-01T02:00-03:00",[0]]];
  const dst=[["2025-11-02T01:00-03:00",[9]],["2025-11-02T01:00-04:00",[5]],["2025-11-02T02:00-04:00",[0]]];
  for (const result of [comparePeriods(regular,dst,0),comparePeriods(dst,regular,0)]) {
    assert.equal(result.count,1);
    assert.equal(result.widest.key,"02:00");
    assert.equal(result.widest.delta,0);
    assert.ok(result.repeated);
  }
});
test("Months are matched by label, including incomplete years and ties",()=>{
  const result=comparePeriods([["2026-01",[1,4]],["2026-03",[1,3]]],[["2025-01",[1,1]],["2025-02",[1,45]],["2025-03",[1,6]]],1);
  assert.equal(result.widest.key,"01");
  assert.deepEqual(result.pairs.map(p=>p.delta),[3,-3]);
  assert.equal(result.referenceCount,3);
  assert.equal(comparePeriods([["2026-01",[1]]],[],0).widest,undefined);
});
test("Only continuous series offer date alignment",()=>{
  const data = label=>({rows:[[label,[3]]]});
  assert.equal(grouping(data("2020-03"),"wind"),"year");
  assert.equal(grouping(data("2020-03-04T05:00"),"point"),null);
  assert.equal(grouping(data("2020-03-04T05:00"),"hourly"),"day");
  assert.equal(grouping(data("2020-03-04 HE 01"),"archive"),"day");
  assert.equal(slot("2020-03-04T05:00+01:00"),"05:00");
  assert.equal(shifted("2024-03-01",-1),"2024-02-29");
});
test("Start with the most recent full day, skip duplicates and partial days",()=>{
  const rows=Array.from({length:24},(_,i)=>hour("2025-11-30",i+1,i));
  rows.push(hour("2025-12-01",1,4));
  assert.equal(completeDay(rows,0),"2025-11-30");
  rows[0]=rows[1];
  assert.equal(completeDay(rows,0),"");
});
