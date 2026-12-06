import {bill} from './peak-model.mjs';
const el=id=>document.getElementById(id), hours=[...document.querySelectorAll('[data-hour]')];
const money=c=>(c/100).toLocaleString('en-CA',{style:'currency',currency:'CAD'});
const amount=v=>v.toLocaleString('en-CA',{maximumFractionDigits:3});
const q=new URLSearchParams(location.search);
for(const key of ['base','shift']){
 if(q.has(key))el(key).value=q.get(key);
 el(key).oninput=render;
}
const mask=/^[01]{5}$/.test(q.get('hours'))?q.get('hours'):'11111';
hours.forEach((b,i)=>{
 b.setAttribute('aria-pressed',String(mask[i]==='1'));
 b.onclick=()=>{b.setAttribute('aria-pressed',String(b.getAttribute('aria-pressed')!=='true'));render()};
});
for(const b of document.querySelectorAll('[data-hits]')){
 b.onclick=()=>{
  hours.forEach((h,i)=>h.setAttribute('aria-pressed',String(i<Number(b.dataset.hits))));
  render();
 };
}
function render(){
 const base=el('base').valueAsNumber,shift=el('shift').valueAsNumber;
 const selected=hours.map(b=>b.getAttribute('aria-pressed')==='true');
 const hits=selected.filter(Boolean).length;
 const after=bill(base,shift,hits),before=bill(base,0,0);
 const valid=!!after&&el('base').validity.valid&&el('shift').validity.valid;
 el('error').hidden=valid;
 for(const key of ['result','dates','monthly','share'])el(key).hidden=!valid;
 if(!valid)return;
 hours.forEach((b,i)=>{
  const load=base-(selected[i]?shift:0);
  b.style.setProperty('--load',(base?100*load/base:0)+'%');
  b.querySelector('span').textContent=(selected[i]?'✓ Shifted':'Unchanged')+' · '+amount(load)+' MW';
 });
 el('count').textContent=hits+' of 5 peak hours selected';
 el('saving').textContent=money(before.total-after.total)+' less';
 el('compare').textContent=money(before.total)+' → '+money(after.total);
 el('math').textContent=amount(after.moved)+' MWh moved outside the five hours. The factory’s share is '+amount(after.used)+' ÷ 122,317.277 = '+after.factor+'.';
 el('after').style.width=(before.total?100*after.total/before.total:0)+'%';
 el('before').style.width=before.total?'100%':'0';
 document.querySelectorAll('#monthly tbody tr').forEach((tr,i)=>{
  tr.cells[2].textContent=money(before.monthly[i]);tr.cells[3].textContent=money(after.monthly[i]);
 });
 const url=new URL(location.href);
 url.search=new URLSearchParams({base,shift,hours:selected.map(Number).join('')});
 url.hash='lab';el('share').href=url;
}
render();
el('lab').hidden=false;
if(new Date().toISOString().slice(0,10)>='2027-07-01')el('expired').hidden=false;
