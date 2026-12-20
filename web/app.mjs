import { landmarks, readingCurve, bestFit, chartTime, csv, dayRows, extent } from "./model.mjs?v=5";

const $ = id => document.getElementById(id);
const number = new Intl.NumberFormat("en-CA", { maximumFractionDigits: 4 });
const dataset = $("series");
const metric = $("metric");
const date = $("date");
let documentData;
let current;
let selected;
let request = 0;
const archives = new Map();
const feed = $("feed");
const preset = new URL(location.href).searchParams;

const trend = $("trend");
const curve=$("curve");
curve.checked=preset.get("curve")!=="0";
trend.checked=preset.get("trend")==="1";
let segments=[];
let fit;
let periods = new Map();

// Use only dates from the current source. Gaps and partial periods stay intact.
function buildPeriods(days) {
  periods = new Map([4,7,10].map(length => [length, [...new Set(
    days.map(stamp=>stamp.slice(0,length)).filter(date=>date.length===length)
  )]]));
}

function syncPeriods() {
  const dates = periods.get(date.value.length) || [];
  const index = dates.indexOf(date.value);
  for (const [id, length] of [["all-dates",0],["recent-year",4],["recent-month",7],["recent-day",10]]) {
    const target = length ? periods.get(length).at(-1) : "";
    const button = $(id);
    button.hidden = target === undefined;
    button.setAttribute("aria-pressed",String(target === date.value));
    button.title = target ? "Show saved readings for "+target : "Show all saved readings";
    button.onclick = () => setPeriod(target);
  }
  for (const [id, delta] of [["previous-period",-1],["next-period",1]]) {
    const button = $(id), target = dates[index+delta];
    button.disabled = !target;
    button.title = target ? "Show "+target : "";
    button.onclick = () => setPeriod(target);
  }
  $("previous-period").parentElement.hidden = !dates.length;
  $("periods").hidden = false;
}

function setPeriod(target) {
  if (!current || target === undefined || date.value === target) return;
  date.value = target;
  selectionLabel(date);
  show();
  saveFilters();
}

for (const [id, delta] of [["prev-reading",-1],["next-reading",1]]) {
  $(id).onclick = () => {
    $("cursor").value = Number($("cursor").value) + delta;
    highlight();
  };
}


function describeFit() {
  const summary=$("trend-summary");
  curve.disabled=!segments.length;
  $("curve-summary").textContent=curve.checked && segments.length
    ? "The solid curve follows the dots. Only the dots are measurements. Breaks mark missing values or unusually long gaps."
    : fit && !segments.length ? "The readings are too far apart to join across the missing intervals." : "";
  trend.disabled=!fit;
  summary.classList.toggle("fitted", Boolean(fit && trend.checked));
  if (!fit) {
    summary.textContent="A best-fit line needs readings at two different times.";
    return;
  }
  if (!trend.checked) {
    summary.textContent="";
    return;
  }
  const units=current.columns[Number(metric.value)].match(/\(([^()]+)\)$/)?.[1] || "";
  const rounded=v=>v.toLocaleString("en-CA",{maximumFractionDigits:Math.abs(v)>=100 ? 0 : 2});
  const sample=fit.count===2 ? "Only two readings are available." :
    "Each dot counts equally. Uneven sampling and seasons can affect the slope.";
  summary.textContent="Fitted trend from about "+rounded(fit.from)+" "+units+" ("+fit.start+") to "+
    rounded(fit.to)+" "+units+" ("+fit.end+"). Only dots are readings. Gaps remain unknown. "+sample;
}

// A wrapping label keeps the entire native selection legible on narrow screens.
function selectionLabel(select) {
  select.nextElementSibling.textContent = select.selectedOptions[0]?.text || "";
}
for (const filter of [dataset,feed,metric,date]) {
  for (const eventName of ["input","change"]) {
    filter.addEventListener(eventName,()=>selectionLabel(filter));
  }
}

function replaceOptions(select, options, value) {
  select.replaceChildren(...options.map(([key, title]) => new Option(title, key)));
  if (options.some(([key]) => key === value)) select.value = value;
  selectionLabel(select);
}

function examples(province) {
  const box = $("examples");
  box.replaceChildren();
  box.hidden = province.id !== "ns";
  if (box.hidden) return;
  const archive = province.archive;
  const lead = document.createElement("p");
  lead.textContent = feed.value === "point"
    ? `Only individual snapshots are saved here. For an hour-by-hour view, open the load archive below. It has ${number.format(archive.count)} readings from ${archive.first} to ${archive.last}.`
    : "Explore Nova Scotia by time scale. The latest date varies by source.";
  box.append(lead);
  for (const [title,source,day,column] of [
    ["Latest hourly day · "+archive.last,"archive",archive.last,0],
    ["Highest saved hourly load · "+archive.peak,"archive",archive.peak,0],
    ["Full hourly history","archive","",0],
    ["Daily demand peaks","peaks","",0],
    ["Wind by month since "+province.extra.wind.first,"wind","",0],
    ["Wind snapshots","point","",1],
    ["Load snapshots","point","",0]
  ]) {
    const a = document.createElement("a");
    a.textContent = title;
    const params = new URLSearchParams({series:"ns",source,metric:column});
    if (day) params.set("date",day);
    a.href = "?"+params+"#calculator";
    box.append(a);
  }
}

function inspect() {
  const row = selected[Number($("cursor").value)];
  const column = Number(metric.value);
  $("reading").textContent = row ? row[0]+" · "+current.columns[column]+" · "+
    (Number.isFinite(row[1][column]) ? number.format(row[1][column]) : "Unreported") : "";
  const value=row?.[1][column];
  $("prev-reading").disabled = Number($("cursor").value) <= 0;
  $("next-reading").disabled = Number($("cursor").value) >= selected.length-1;
  $("meter").hidden = !row || $("inspect").hidden;
  if (row) {
    const title = current.columns[column];
    const units = title.match(/\(([^()]+)\)$/)?.[1] || "";
    $("meter-place").textContent = dataset.selectedOptions[0].text+" · "+title.replace(/\s*\([^()]+\)$/,"");
    $("meter-value").textContent = Number.isFinite(value) ? number.format(value) : "Unreported";
    $("meter-unit").textContent = Number.isFinite(value) ? units : "";
    $("meter-number").classList.toggle("long-number",$("meter-value").textContent.length > 8);
    $("meter-time").textContent = "Selected · "+row[0];
  }
  const numbers=selected.map(r=>r[1][column]).filter(Number.isFinite);
  const lower=numbers.filter(n=>n<value).length, equal=numbers.filter(n=>n===value).length;
  $("rank").textContent=Number.isFinite(value)
    ? lower+" lower · "+equal+" equal · "+(numbers.length-lower-equal)+" higher in this window. "+(selected.length-numbers.length)+" unreported."
    : "This observation has no reported value.";
  $("cursor").setAttribute("aria-valuetext",$("reading").textContent);
}

function chart(rows, column, stats) {
  const canvas = $("plot");
  const w = Math.max(240,canvas.clientWidth), h = 260;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = w*ratio;
  canvas.height = h*ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio,ratio);
  if (!stats) return;
  const first = chartTime(rows[0][0]), last = chartTime(rows.at(-1)[0]);
  const left = 75, right = w-10, top = 18, bottom = h-38;
  const line = trend.checked && fit;
  const min = line ? Math.min(stats.min,line.from,line.to) : stats.min;
  const max = line ? Math.max(stats.max,line.from,line.to) : stats.max;
  const span = max-min || Math.max(1,Math.abs(max)*.1);
  const low = max === min ? min-span/2 : min;
  const ink = getComputedStyle(document.documentElement).getPropertyValue("--ink").trim();
  const tx = time => left + (last === first ? .5 : (time-first)/(last-first))*(right-left);
  const x = when => tx(chartTime(when));
  const y = value => bottom-(value-low)/span*(bottom-top);
  ctx.font = "12px system-ui";
  ctx.fillStyle = ink;
  ctx.textAlign = "right";
  const axis=new Intl.NumberFormat("en-CA",{maximumFractionDigits:Math.max(0,Math.min(6,Math.ceil(2-Math.log10(span))))});
  for (let i=0;i<=4;i++) {
    const v=low+i*span/4;
    ctx.globalAlpha=.18;
    ctx.fillRect(left,y(v),right-left,1);
    ctx.globalAlpha=1;
    ctx.fillText(axis.format(v),left-7,y(v)+4,left-10);
  }
  const sameDay=rows[0][0].length>10 && rows[0][0].slice(0,10)===rows.at(-1)[0].slice(0,10);
  const tick=s=>sameDay ? s.slice(11,16) : s.slice(0,10);
  ctx.fillText(tick(rows.at(-1)[0]),right,h-12);
  ctx.textAlign="left";
  if (rows.length>1) ctx.fillText(tick(rows[0][0]),left,h-12);
  if(curve.checked && segments.length) {
    ctx.save();
    ctx.strokeStyle=getComputedStyle($("trend-controls")).getPropertyValue("--curve").trim();
    ctx.lineWidth=rows.length>1000 ? 1 : 2.4;
    ctx.globalAlpha=rows.length>1000 ? .42 : 1;
    ctx.beginPath();
    let lastTime;
    for(const [a,b,c,d,e,f,g,h] of segments) {
      if(a!==lastTime) ctx.moveTo(tx(a),y(b));
      ctx.bezierCurveTo(tx(c),y(d),tx(e),y(f),tx(g),y(h));
      lastTime=g;
    }
    ctx.stroke();
    ctx.restore();
  }
  ctx.globalAlpha=rows.length>1000 ? .28 : 1;
  for (const [when, readings] of rows) {
    const value=readings[column];
    if (!Number.isFinite(value)) continue;
    ctx.beginPath();
    ctx.arc(x(when),y(value),Math.max(1, Math.min(3.6, (right-left)/stats.count * 0.9)),0,2*Math.PI);
    ctx.fill();
  }
  if (line) {
    ctx.save();
    ctx.globalAlpha=1;
    ctx.setLineDash([9,5]);
    ctx.beginPath();
    ctx.moveTo(x(line.start),y(line.from));
    ctx.lineTo(x(line.end),y(line.to));
    // A narrow halo keeps the dashes legible on dense hourly plots.
    const style=getComputedStyle($("trend-controls"));
    ctx.strokeStyle=style.getPropertyValue("--surface").trim();
    ctx.lineWidth=4;
    ctx.stroke();
    ctx.strokeStyle=style.getPropertyValue("--trend").trim();
    ctx.lineWidth=2.5;
    ctx.stroke();
    ctx.restore();
  }
  const row=rows[Number($("cursor").value)];
  if (row) {
    ctx.globalAlpha=1;
    ctx.fillStyle="#d47b30";
    ctx.fillRect(x(row[0]),top,1.5,bottom-top);
    if (Number.isFinite(row[1][column])) {
      ctx.beginPath();
      ctx.arc(x(row[0]),y(row[1][column]),6,0,2*Math.PI);
      ctx.fill();
      ctx.strokeStyle=ink;
      ctx.stroke();
    }
  }
}

let limit=48;
function show(keep=false) {
  if (keep !== true) limit=48;
  if (!current) return;
  const column = Number(metric.value);
  syncPeriods();
  selected = dayRows(current, date.value);
  const stats = extent(selected, column);
  const title = current.columns[column];
  const place = dataset.selectedOptions[0].text;
  const caption = $("caption");
  caption.textContent = stats?.count === 1 ? `${place} · ${title} · 1 measurement · ${number.format(stats.min)}`
    : stats ? `${place} · ${title} · ${number.format(stats.count)} measurements · ${number.format(stats.min)} to ${number.format(stats.max)}` : "No reported measurements in the selected window.";
  if (stats && title.startsWith("Flow to ")) caption.textContent += " · Positive flows leave New Brunswick.";
  $("range").textContent = selected.length === 1 ? selected[0][0] : selected.length ? `${selected[0][0]} to ${selected.at(-1)[0]}` : "";
  $("plot").setAttribute("aria-label", caption.textContent);
  segments = readingCurve(selected,column);
  fit = bestFit(selected,column);
  describeFit();
  $("trend-controls").hidden = !stats;
  $("plot").hidden = !stats;
  $("inspect").hidden=!stats;
  $("landmarks").hidden=!stats;
  $("quantiles").replaceChildren(...landmarks(selected,column).map(point=>{
    const button=document.createElement("button");
    button.type="button";
    button.textContent=point.label+" · "+number.format(point.value)+" · "+point.when;
    button.onclick=()=>{$("cursor").value=point.index;highlight();};
    return button;
  }));
  $("cursor").max=Math.max(0,selected.length-1);
  if (keep !== true) $("cursor").value=$("cursor").max;
  inspect();
  chart(selected, column, stats);

  const table = $("table");
  table.replaceChildren();
  const header = table.createTHead().insertRow();
  for (const title of ["Observation", ...current.columns]) {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = title;
    header.append(cell);
  }
  const body = table.createTBody();
  for (const [when, values] of selected.slice(-limit).reverse()) {
    const row = body.insertRow();
    row.insertCell().textContent = when;
    values.forEach((value,i)=>{
      const flag=current.flags?.[when]?.[i];
      row.insertCell().textContent=(Number.isFinite(value) ? number.format(value) : "Unreported")+(flag ? " ["+flag+"]" : "");
    });
  }
  $("more").hidden=selected.length<=limit;
  $("row-count").textContent = selected.length > limit ? `Showing the latest ${limit} observations. The CSV includes the complete selection.` : "";
  $("export").disabled = !selected.length;
}

function changeSeries(dateValue = "", feedValue = "", metricValue = "") {
  const province = documentData.series.find(item => item.id === dataset.value);
  if (!province) return;
  const note = $("region-story");
  note.hidden = !["nu","nt","ca"].includes(province.id);
  note.href = province.guide + (province.id === "ca" ? "" : "#shift");
  note.textContent = ({
    nu:"Why did Nunavut jump in October 2024? Compare industrial generators with utilities →",
    nt:"Why did Northwest Territories generation fall in 2026? See who generated less →",
    ca:"Which sources and provinces changed the national total? Compare the month and year →"
  })[province.id] || "";
  $("guide").href=province.guide;
  $("guide").textContent=province.name+" guide";
  const sources = [[province.primary || "point", province.label]];
  if (province.archive) sources.push(["archive", province.archive.label]);
  for (const [key,extra] of Object.entries(province.extra || {})) sources.push([key,extra.label]);
  replaceOptions(feed, sources, feedValue || province.defaultFeed || "point");
  feed.disabled = sources.length < 2;
  changeFeed(province, dateValue, metricValue);
}
async function changeFeed(province, presetDate = "", presetMetric = "") {
  const token = ++request;
  current = null;
  $("periods").hidden = $("meter").hidden = $("landmarks").hidden = true;
  metric.disabled = true;
  date.disabled = true;
  $("export").disabled = true;
  $("trend-controls").hidden = $("plot").hidden = $("inspect").hidden = $("more").hidden = true;
  examples(province);
  $("table").replaceChildren();
  $("caption").textContent = "Loading observations…";
  $("range").textContent = "";
  $("row-count").textContent = "";
  $("retrieved").textContent = "";
  $("source").href = province.source;
  $("source").textContent = province.publisher;
  $("context").textContent = "";
  $("doi").hidden=$("licence").hidden=$("files").hidden=true;
  try {
    let data = province.extra?.[feed.value] || province;
    const path = feed.value === "archive" ? province.archive.path : data.path;
    if (path) {
      if (!archives.has(path)) archives.set(path, fetch(new URL(path, import.meta.url)).then(response => {
        if (!response.ok) throw Error("The saved archive could not be loaded.");
        return response.json();
      }).catch(error => { archives.delete(path); throw error; }));
      data = await archives.get(path);
    }
    if (request !== token) return;
    current = data;
    if (path && data.inputs) {
      $("files").href=path;
      $("files").hidden=false;
    }
    if (data.licence) {
      $("licence").href=data.licence;
      $("licence").hidden=false;
    }
  } catch(error) {
    if (token === request) $("caption").textContent = error.message;
    return;
  }
  $("retrieved").textContent = (current.annualFiles ? "Recent files checked " : "Source checked ") + current.checked_at.slice(0,16).replace("T"," ") + " UTC. Latest saved observation · "+current.rows.at(-1)[0]+".";
  if (current.annualFiles) $("retrieved").textContent += " Earlier annual files and their capture dates are in the Nova Scotia guide.";
  replaceOptions(metric, current.columns.map((title, index) => [String(index), title]), presetMetric);
  const days = [...new Set(current.rows.map(([when]) => when.slice(0, 10)))];
  buildPeriods(days);
  days.reverse();
  const years=[...new Set(days.map(d=>d.slice(0,4)))];
  const months=[...new Set(days.filter(d=>d.length>7).map(d=>d.slice(0,7)))];
  replaceOptions(date, [["","All captured dates"],...years.map(year=>[year,"Year · "+year]),
    ...months.map(month=>[month,"Month · "+month]),...days.map(day=>[day,day])],presetDate);
  if (presetDate && !date.value) $("retrieved").textContent += " The requested date is unavailable. Showing all saved dates.";
  metric.disabled = false;
  date.disabled = false;
  $("context").textContent = current.note;
  $("source").href = current.source;
  $("source").textContent = `${current.publisher} source data`;
  const doi = $("doi");
  doi.hidden = !current.doi;
  if (current.doi) doi.href = "https://doi.org/" + current.doi;
  show();
}

$("more").addEventListener("click",()=>{ limit+=48; show(true); });
function highlight() {
  if (!current || !selected?.length) return;
  inspect();
  const column=Number(metric.value);
  chart(selected,column,extent(selected,column));
}
$("cursor").addEventListener("input",highlight);
for(const control of [curve,trend]) control.addEventListener("change",()=>{
  describeFit();
  highlight();
  saveFilters();
});
window.addEventListener("resize",highlight);
window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change",highlight);
$("plot").addEventListener("click",event=>{
  const fraction=(event.offsetX-75)/Math.max(1,$("plot").clientWidth-85);
  const start=chartTime(selected[0][0]);
  const target=start+fraction*(chartTime(selected.at(-1)[0])-start);
  let best=Infinity;
  selected.forEach(([when,values],i)=>{
    const diff=Math.abs(chartTime(when)-target);
    if (Number.isFinite(values[Number(metric.value)]) && diff<best) {
      best=diff;
      $("cursor").value=i;
    }
  });
  highlight();
});
for (const node of [date, metric]) node.addEventListener("change", show);
dataset.addEventListener("change", () => { changeSeries(); saveFilters(); });
feed.addEventListener("change", () => { changeSeries("", feed.value); saveFilters(); });
function saveFilters() {
  const url = new URL(location.href);
  url.searchParams.set("series", dataset.value);
  url.searchParams.set("source", feed.value);
  for (const [key, value] of [["metric",metric.value], ["date",date.value]]) {
    if (current && value) url.searchParams.set(key,value);
    else url.searchParams.delete(key);
  }
  if (trend.checked) url.searchParams.set("trend","1");
  else url.searchParams.delete("trend");
  if (curve.checked) url.searchParams.delete("curve");
  else url.searchParams.set("curve","0");
  history.replaceState(null, "", url);
}
for (const control of [date, metric]) control.addEventListener("change", saveFilters);
$("export").addEventListener("click", () => {
  const credit = current.csv_credit || (current.licence ? "© Hydro-Québec · "+current.licence+" · "+current.source+" · Local timestamps, ambiguous duplicates omitted" : "");
  const url = URL.createObjectURL(new Blob([csv(selected, current.columns, current.flags, credit)], { type: "text/csv" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `${dataset.value}-${feed.value}-observations.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
try {
  const result = await fetch(new URL("data/series.json", import.meta.url));
  if (!result.ok) throw new Error("The saved observations could not be loaded.");
  documentData = await result.json();
  replaceOptions(dataset, documentData.series.map(item => [item.id, item.name]).sort((a,b)=>a[1].localeCompare(b[1])), preset.get("series") || "bc");
  $("retrieved").textContent = `Source snapshot retrieved ${documentData.captured.slice(0, 10)} UTC.`;
  // Older links could specify a saved point date or wind column without naming the feed.
  const legacy = dataset.value==="ns" && (preset.get("metric")==="1" ||
    documentData.series.find(s=>s.id==="ns").rows.some(([when])=>when.startsWith(preset.get("date") || "never")));
  changeSeries(preset.get("date"), preset.get("source") || (legacy ? "point" : ""), preset.get("metric"));
} catch (error) {
  $("retrieved").textContent = error.message;
}
