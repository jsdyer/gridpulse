import assert from "node:assert/strict";
import test from "node:test";
import { chartTime, csv, dayRows, extent } from "../web/model.mjs";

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
