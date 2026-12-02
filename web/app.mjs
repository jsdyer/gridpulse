import { chartTime, csv, dayRows, extent } from "./model.mjs";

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

function replaceOptions(select, options, value) {
  select.replaceChildren(...options.map(([key, title]) => new Option(title, key)));
  if (options.some(([key]) => key === value)) select.value = value;
}

function chart(rows, column, stats) {
  const canvas = $("plot");
  const ctx = canvas.getContext("2d");
  const [w, h] = [canvas.width, canvas.height];
  ctx.clearRect(0, 0, w, h);
  if (!stats) return;
  const first = chartTime(rows[0][0]);
  const last = chartTime(rows.at(-1)[0]);
  const margin = 14;
  const range = stats.max - stats.min;
  const ink = getComputedStyle(document.documentElement).getPropertyValue("--ink").trim();
  ctx.fillStyle = ink;
  ctx.globalAlpha = 0.22;
  for (let i = 0; i <= 4; i++) ctx.fillRect(margin, margin + i * (h - margin * 2) / 4, w - margin * 2, 1);
  ctx.globalAlpha = 1;
  for (const [when, readings] of rows) {
    const value = readings[column];
    const time = chartTime(when);
    if (!Number.isFinite(value) || !Number.isFinite(time)) continue;
    const x = margin + (last === first ? 0.5 : (time - first) / (last - first)) * (w - margin * 2);
    const y = h - margin - (range ? (value - stats.min) / range : 0.5) * (h - margin * 2);
    ctx.beginPath();
    ctx.arc(x, y, 2.8, 0, 2 * Math.PI);
    ctx.fill();
  }
}

function show() {
  if (!current) return;
  const column = Number(metric.value);
  selected = dayRows(current, date.value);
  const stats = extent(selected, column);
  const title = current.columns[column];
  const caption = $("caption");
  caption.textContent = stats ? `${title} · ${number.format(stats.count)} measurements · ${number.format(stats.min)} to ${number.format(stats.max)}` : "No reported measurements in the selected window.";
  $("range").textContent = selected.length ? `${selected[0][0]} to ${selected.at(-1)[0]}` : "";
  $("plot").setAttribute("aria-label", caption.textContent);
  $("plot").hidden = !stats;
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
  for (const [when, values] of selected.slice(-48).reverse()) {
    const row = body.insertRow();
    row.insertCell().textContent = when;
    for (const value of values) row.insertCell().textContent = Number.isFinite(value) ? number.format(value) : "Unreported";
  }
  $("row-count").textContent = selected.length > 48 ? "Showing the last 48 observations. The CSV includes the complete selection." : "";
  $("export").disabled = !selected.length;
}

function changeSeries(dateValue = "", feedValue = "", metricValue = "") {
  const province = documentData.series.find(item => item.id === dataset.value);
  if (!province) return;
  const sources = [["point", province.label]];
  if (province.archive) sources.push(["archive", province.archive.label]);
  replaceOptions(feed, sources, feedValue || province.defaultFeed || "point");
  feed.disabled = sources.length < 2;
  changeFeed(province, dateValue, metricValue);
}
async function changeFeed(province, presetDate = "", presetMetric = "") {
  const token = ++request;
  current = null;
  metric.disabled = true;
  date.disabled = true;
  $("export").disabled = true;
  $("plot").hidden = true;
  $("table").replaceChildren();
  $("caption").textContent = "Loading observations…";
  $("range").textContent = "";
  $("row-count").textContent = "";
  $("retrieved").textContent = "";
  $("source").href = province.source;
  $("source").textContent = province.publisher;
  $("context").textContent = "";
  try {
    let data = province;
    if (feed.value === "archive") {
      const path = province.archive.path;
      if (!archives.has(path)) archives.set(path, fetch(new URL(path, import.meta.url)).then(response => {
        if (!response.ok) throw Error("The saved archive could not be loaded.");
        return response.json();
      }).catch(error => { archives.delete(path); throw error; }));
      data = await archives.get(path);
    }
    if (request !== token) return;
    current = data;
  } catch(error) {
    if (token === request) $("caption").textContent = error.message;
    return;
  }
  $("retrieved").textContent = "Source checked " + current.checked_at.slice(0, 10) + " UTC.";
  replaceOptions(metric, current.columns.map((title, index) => [String(index), title]), presetMetric);
  const days = [...new Set(current.rows.map(([when]) => when.slice(0, 10)))].reverse();
  replaceOptions(date, [["", "All captured dates"], ...days.map(day => [day, day])], presetDate);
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
  history.replaceState(null, "", url);
}
for (const control of [date, metric]) control.addEventListener("change", saveFilters);
$("export").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([csv(selected, current.columns)], { type: "text/csv" }));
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
  replaceOptions(dataset, documentData.series.map(item => [item.id, item.name]), preset.get("series"));
  $("retrieved").textContent = `Source snapshot retrieved ${documentData.captured.slice(0, 10)} UTC.`;
  changeSeries(preset.get("date"), preset.get("source"), preset.get("metric"));
} catch (error) {
  $("retrieved").textContent = error.message;
}
