import {comparePeriods, shifted, slot} from "./matches.mjs";
import {csv, dayRows} from "./model.mjs";

const $ = id => document.getElementById(id);
const number = new Intl.NumberFormat("en-CA",{maximumFractionDigits:4});
const shortMonth = new Intl.DateTimeFormat("en-CA",{month:"short",timeZone:"UTC"});
const dayLabel = new Intl.DateTimeFormat("en-CA",{month:"short",day:"numeric",year:"numeric",timeZone:"UTC"});
export function stamp(label){
  if (label?.length === 10) return dayLabel.format(Date.parse(label+"T00:00Z"));
  if (label?.length === 7) return shortMonth.format(Date.parse(label+"-01T00:00Z"))+" "+label.slice(0,4);
  return label;
}
const keyName = pair => pair.when.length===7 ? stamp(pair.when).slice(0,-5) : pair.key;
const difference = (n,unit) => n===0 ? "No change" : number.format(Math.abs(n))+" "+unit+(n>0?" higher":" lower");
const unitOf = column => column.match(/\(([^()]+)\)$/)?.[1] || "";
const baseline = $("baseline");
let activeOption;

export function clearComparison(){
  $("against").hidden=$("match").hidden=$("launch-pair").hidden=$("compare-export").hidden=true;
  $("comparison-note").textContent="";
  $("other-reading").textContent="";
  baseline.replaceChildren();
}

// Create the list only when the feed is changed. A large archive has thousands of dates.
export function prepareComparison(mode,periods){
  if (!mode) return;
  const dates=periods.get(mode==="day"?10:4);
  const fragment=document.createDocumentFragment();
  fragment.append(new Option("No comparison",""));
  for (let i=dates.length-1;i>=0;--i) fragment.append(new Option(stamp(dates[i]),dates[i]));
  baseline.replaceChildren(fragment);
}

export function updateComparison({mode,data,rows,metric,period,periods,requested,jump,open,down,credit}){
  const day=mode==="day", size=day?10:4;
  const possible=mode && periods.get(size).length>1;
  const active=possible && period.length===size;
  $("launch-pair").hidden=!possible||active;
  $("against").hidden=!active;
  $("comparison-note").textContent="";
  $("match").hidden=$("compare-export").hidden=true;
  $("other-reading").textContent="";
  if (!active) {
    baseline.value="";
    if (possible) {
      $("launch-pair").textContent=day?"Compare days":"Compare years";
      $("launch-pair").onclick=()=>open();
    }
    return null;
  }
  $("against-label").textContent=day?"Compare with another day":"Compare with another year";
  if (activeOption) activeOption.disabled=false;
  const current=baseline.querySelector('option[value="'+period+'"]');
  if (current) current.disabled=true;
  activeOption=current;
  const list=periods.get(size);
  const prior=day?shifted(period,-1):String(+period-1);
  const week=day?shifted(period,-7):"";
  const suggested=[week,prior,list[list.indexOf(period)-1],list[list.indexOf(period)+1]].find(d=>list.includes(d));
  const desired=requested==="suggest"?suggested:requested;
  baseline.value=desired!==period&&list.includes(desired)?desired:"";
  const against=baseline.value;
  for(const [id,target] of [["prior",prior],["week",week]]){
    const button=$(id);
    button.hidden=!target;
    button.disabled=!list.includes(target);
    button.title=target?stamp(target):"";
    button.setAttribute("aria-pressed",String(Boolean(target&&target===against)));
    button.onclick=()=>{ baseline.value=target;baseline.dispatchEvent(new Event("change")); };
  }
  $("prior").textContent=day?"Day before":"Year before";
  $("flip-periods").disabled=!against;
  $("flip-periods").onclick=()=>open(against,period);
  if (!against) {
    if (desired) $("comparison-note").textContent="That comparison is unavailable. Choose a different saved period.";
    return null;
  }
  const title=data.columns[metric], unit=unitOf(title);
  const result=comparePeriods(rows,dayRows(data,against),metric);
  const {count,widest,repeated}=result;
  const subjects=day?"hours":"months";
  const matched=count+" "+(count===1?subjects.slice(0,-1):subjects);
  const summary=count===rows.length && count===result.referenceCount
    ? (count===1?"One matching "+subjects.slice(0,-1):"All "+matched+" match")
    : (count===1?"One matching "+subjects.slice(0,-1):matched+" in common")+
      " · "+stamp(period)+" has "+rows.length+" readings and "+stamp(against)+" has "+result.referenceCount;
  $("comparison-note").textContent=summary+". "+(day?"Hours use the publisher’s clock.":"Months align by calendar month.")+
    (repeated?" Repeated clock labels are excluded.":"");
  if (!count) return null;
  $("match").hidden=false;
  $("primary-key").textContent=stamp(period);
  $("reference-key").textContent=stamp(against);
  $("gap-label").textContent=widest.delta?"Biggest gap · "+keyName(widest)+" · "+difference(widest.delta,unit):"All matched values are equal";
  $("gap-label").onclick=()=>jump(widest.index);
  $("compare-export").hidden=false;
  $("compare-export").onclick=()=>{
    const columns=["First · "+title,"Comparison timestamp","Comparison · "+title,"First minus comparison ("+unit+")","First flag","Comparison flag","Source"];
    const pairs=result.pairs.filter(Boolean).map(p=>[p.when,[p.first,p.against,p.second,Number(p.delta.toFixed(8)),
      data.flags?.[p.when]?.[metric],data.flags?.[p.against]?.[metric],data.source]]);
    down(csv(pairs,columns,null,credit),period+"-vs-"+against);
  };
  return result;
}

export function readPair(result,index,title){
  if (!result) return;
  const pair=result.pairs[index],unit=unitOf(title);
  $("other-reading").textContent=pair?
    stamp(baseline.value)+" · "+number.format(pair.second)+" "+unit+" · "+(pair.delta?"First period "+difference(pair.delta,unit):"Same reading"):
    "No unique reported match for this reading.";
}

export function pairedLines(ctx,result,x,y,colour,curve){
  ctx.save();
  ctx.strokeStyle=colour;
  ctx.fillStyle=colour;
  ctx.setLineDash([6,4]);
  ctx.lineWidth=2.4;
  ctx.beginPath();
  let lastSlot;
  // Break lines at absent measurements, even when a row was omitted entirely.
  for (const pair of result.pairs) {
    if (!pair) { lastSlot=undefined; continue; }
    const pos=parseInt(slot(pair.when).replace("HE ",""),10);
    if (pos===lastSlot+1) ctx.lineTo(x(pair.when),y(pair.second));
    else ctx.moveTo(x(pair.when),y(pair.second));
    lastSlot=pos;
  }
  if (curve) ctx.stroke();
  for (const pair of result.pairs) {
    if (pair) ctx.fillRect(x(pair.when)-3,y(pair.second)-3,6,6);
  }
  ctx.restore();
}
