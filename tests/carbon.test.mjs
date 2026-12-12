import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {settings} from '../web/carbon/settings.mjs';
import {apiURL, normalize, validDate, clock, period, compare, choices, estimate, mixRows} from '../web/carbon/model.mjs';

const date='2026-12-10';
const example=JSON.parse(fs.readFileSync(new URL('../web/carbon/example.json',import.meta.url),'utf8'));
const [scotland,london]=[16,13].map(id=>example.regions.find(r=>r.id===id));

test('API requests span one calendar day in UTC, including year and clock changes',()=>{
  assert.equal(apiURL('2024-12-31'),'https://api.carbonintensity.org.uk/regional/intensity/2024-12-31T00:00Z/2025-01-01T00:00Z');
  assert.match(apiURL('2026-10-25'),/2026-10-26T00:00Z$/);
  assert.ok(!validDate('2026-02-29'));
  assert.throws(()=>apiURL('2024-12-31?x'));
  assert.equal(clock(11),'05:30');
  assert.equal(period(46,2),'23:00–24:00');
});

const region=(id,v)=>({regionid:id,shortname:'Area '+id,intensity:{forecast:v},
  generationmix:[{fuel:'wind',perc:0},{fuel:'solar',perc:null},{fuel:'windmills',perc:105}]});
const slot=(from,to,regions)=>({from:from+'Z',to:to+'Z',regions});
test('previous midnight, missing and malformed values stay distinct from zero',()=>{
  const raw={data:[
    slot('2026-12-09T23:30',date+'T00:00',[region(22,42)]),
    slot(date+'T00:00',date+'T00:30',[region(22,0),region(23,10),region(2,null)]),
    slot(date+'T00:30',date+'T01:00',[region(22,-10),region(24,0)]),
    slot(date+'T01:00',date+'T02:00',[region(23,55)])
  ]};
  const data=normalize(raw,date,'2026-12-11');
  assert.deepEqual(data.regions.map(r=>r.id),[22,23,24]);
  const pick=choices(data,new URLSearchParams('a=24&b=22'),settings);
  assert.equal(pick.pair[0].id,24);
  assert.equal(data.regions[0].slots[0].value,0);
  assert.equal(data.regions[0].slots[1],null);
  assert.equal(data.regions[1].slots[2],null);
  assert.deepEqual(mixRows(pick.pair,0),[{fuel:'wind',shares:[null,0]}]);
  assert.equal(estimate(data.regions[0],0,2,1),null);
  assert.equal(compare(pick.pair,1,1).windows.length,0);
  raw.data.push(raw.data[1]);
  assert.throws(()=>normalize(raw,date,'2026-12-11'),/Overlapping/);
  assert.throws(()=>normalize({data:[]},date,'2026-12-11'));
});

test('dated charge example and lower starts use unrounded means',()=>{
  assert.equal(example.date,settings.example);
  assert.equal(example.source,apiURL(example.date));
  assert.deepEqual(estimate(london,36,4,10),{start:36,grams:1570,mean:157});
  assert.equal(estimate(scotland,36,4,10).grams,0);
  const stats=compare([scotland,london],4,10);
  assert.equal(stats.windows.length,45);
  assert.equal(stats.best[0].start,0);
  assert.deepEqual(stats.best[1],{start:7,grams:502.5,mean:50.25});
  assert.equal(estimate(scotland,47,2,1),null);
  assert.equal(estimate(scotland,0,48,0),null);
  assert.equal(compare([london,scotland],48,1).windows.length,1);
  assert.deepEqual(mixRows([scotland,london],36)[0],{fuel:'wind',shares:[83.1,37.9]});
});

test('lowest windows contain all half-hours in both areas and skip gaps',()=>{
  const region=values=>({slots:values.map(value=>value===null?null:{value})});
  const stats=compare([region([0,0,8,18]),region([null,15,12,0])],2,1);
  assert.equal(stats.windows.length,2);
  assert.equal(stats.best[0].start,1);
  assert.equal(stats.best[1].start,2);
});

test('shared settings must select distinct available areas and sensible loads',()=>{
  const select=q=>choices(example,new URLSearchParams(q),settings);
  const bad=select('a=13&b=13&slots=999&energy=-2&start=50');
  assert.notEqual(bad.pair[0],bad.pair[1]);
  assert.equal(bad.count,settings.slots);
  assert.equal(bad.kWh,settings.kWh);
  assert.equal(bad.start,settings.start);
  const ok=select('a=7&b=14&slots=1&energy=1.5&start=0');
  assert.deepEqual(ok.pair.map(r=>r.id),[7,14]);
  assert.equal(ok.start,0);
  assert.equal(ok.kWh,1.5);
});
