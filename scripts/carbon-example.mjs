// Refresh this intentionally dated teaching example only when changing the lesson.
import fs from 'node:fs/promises';
import {apiURL,normalize} from '../web/carbon/model.mjs';
import {settings} from '../web/carbon/settings.mjs';
const input=process.argv[2], checked=process.argv[3];
const url=apiURL(settings.example);
let raw;
if (input) {
  if (!checked || !Number.isFinite(Date.parse(checked))) throw Error('Supply the UTC retrieval time.');
  raw=JSON.parse(await fs.readFile(input,'utf8'));
} else {
  const result=await fetch(url,{signal:AbortSignal.timeout(settings.requestTimeout)});
  if (!result.ok) throw Error('Provider unavailable. Existing example preserved.');
  raw=await result.json();
}
const data=normalize(raw,settings.example,checked || new Date().toISOString());
if (!settings.pair.every(id=>data.regions.find(r=>r.id===id)?.slots.every(Boolean))) {
  throw Error('The opening example needs a complete day for both areas.');
}
const example={...data,source:url,credit:'National Energy System Operator, Carbon Intensity API. Adapted by CoolCode. CC BY 4.0 https://creativecommons.org/licenses/by/4.0/'};
await fs.writeFile(new URL('../web/carbon/example.json',import.meta.url),JSON.stringify(example)+'\n');
