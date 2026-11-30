import test from 'node:test';
import assert from 'node:assert/strict';
import {comparison} from '../web/monthly-generation/compare.mjs';
test('only the selected month is compared, and blank, zero and flagged measurements stay distinct',()=>{
  const rows=[['Wind','A','2025-01',0,'p',0],['Wind','B','2025-01',22,'',5.1],['Nuclear','A','2025-01',80,'',40],['Nuclear','B','2024-01',99,'',50]];
  const report=comparison(rows,'2025-01','A','B');
  assert.deepEqual(report.body,[['Nuclear','80','40%','—','—'],['Wind','0 [p]','0%','22','5.1%']]);
});
