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
