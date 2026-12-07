import assert from "node:assert/strict";
import test from "node:test";
import { readingCurve, bestFit, chartTime, csv, dayRows, extent } from "../web/model.mjs";

test("filters by observation day and keeps zero while excluding missing data", () => {
  const rows = [["2026-11-28T01:00Z", [0]], ["2026-11-28T02:00Z", [null]], ["2026-11-29T01:00Z", [5]]];
  assert.equal(dayRows({ rows }, "2026-11-28").length, 2);
  assert.deepEqual(extent(rows, 0), { min: 0, max: 5, count: 2 });
  assert.equal(extent(rows, 1), null);
});

test("preserves hour endings and raw observation columns", () => {
  assert.equal(chartTime("2026-11-28 HE 24"), Date.parse("2026-11-29T00:00:00Z"));
  assert.equal(chartTime("2026-11-28T09:12"), Date.parse("2026-11-28T09:12:00Z"));
  assert.match(csv([["2026-11-28 HE 24", [0]]], ["Load (MW)"]), /"2026-11-28 HE 24","0"$/);
});

test("monthly wind uses calendar spacing and year/month selections retain original labels", () => {
  assert.equal(chartTime("2024-03")-chartTime("2024-02"),29*86400000);
  const rows=[["2024-02",[0]],["2024-03",[50]],["2025-01",[22]]];
  assert.deepEqual(dayRows({rows},"2024"),rows.slice(0,2));
  assert.deepEqual(dayRows({rows},"2024-02"),rows.slice(0,1));
});

test("the repeated Atlantic hour stays separate and monthly exports retain missing flags",()=>{
  assert.equal(chartTime("2026-11-01T01:00-04:00")-chartTime("2026-11-01T01:00-03:00"),3600000);
  const data=csv([["2026-01",[0,null]]],["Generated","Received"],{"2026-01":["",".."]});
  assert.match(data,/"Received status"/);
  assert.match(data,/"0","","","\.\."$/);
});

test("best fit uses elapsed time, ignores missing values and ends at reported readings",()=>{
  const rows=[["2024-01",[null]],["2024-02",[0]],["2024-03",[29]],["2024-04",[60]],["2025-01",[null]]];
  const fit=bestFit(rows,0);
  assert.equal(fit.count,3);
  assert.equal(fit.start,"2024-02");
  assert.equal(fit.end,"2024-04");
  assert.ok(Math.abs(fit.from)<1e-10 && Math.abs(fit.to-60)<1e-10);
  assert.equal(bestFit(rows,1),null);
});

test("all reported dots influence the fit, including the repeated Atlantic hour",()=>{
  const rows=[["2026-11-01T01:00-03:00",[6]],["2026-11-01T01:00-04:00",[3]],["2026-11-01T02:00-04:00",[6]]];
  const fit=bestFit(rows,0);
  assert.equal(fit.from,5);
  assert.equal(fit.to,5);
  assert.equal(bestFit(rows.slice(0,2),0).to,3);
  assert.equal(bestFit([rows[0],rows[0]],0),null);
  assert.equal(bestFit(rows.slice(0,1),0),null);
});

test("curve passes through observations, turns at peaks and never invents extremes",()=>{
  const rows=[2,9,4,4,6].map((v,i)=>["2026-0"+(i+1),[v]]);
  const path=readingCurve(rows,0);
  assert.equal(path.length,4);
  path.forEach(([x,y,c,d,e,f,end,z],i)=>{
    assert.deepEqual([x,y,end,z],[chartTime(rows[i][0]),rows[i][1][0],chartTime(rows[i+1][0]),rows[i+1][1][0]]);
    assert.ok(x<c && c<e && e<end);
    for(const v of [d,f]) assert.ok(v>=Math.min(y,z) && v<=Math.max(y,z));
  });
  assert.equal(path[0][5],9);
  assert.equal(path[1][3],9);
});

test("missing readings and long gaps break the curve",()=>{
  assert.deepEqual(readingCurve([["2026-01",[0]],["2026-03",[3]]],0),[]);
  assert.deepEqual(readingCurve([["2026-01",[0]],["2026-02",[null]],["2026-03",[3]]],0),[]);
  const hourly=[0,1,2,8,9].map(i=>["2026-01-01T0"+i+":00Z",[i]]);
  assert.equal(readingCurve(hourly,0).length,3);
  assert.deepEqual(readingCurve([],0),[]);
});

import {landmarks} from "../web/model.mjs";
test("jump targets skip gaps, keep negative flows and take the first tied reading",()=>{
  const points=landmarks([3,null,-5,3,7].map((n,i)=>[i,[n]]),0);
  assert.deepEqual(points.map(p=>p.index),[2,0,0,0,4]);
});
