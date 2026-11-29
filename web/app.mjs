import { chartTime, csv, dayRows, extent } from "./model.mjs";

const $ = id => document.getElementById(id);
const number = new Intl.NumberFormat("en-CA", { maximumFractionDigits: 4 });
const dataset = $("series");
const metric = $("metric");
const date = $("date");
let documentData;
let current;
let selected;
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

function changeSeries(presetDate = "") {
  current = documentData.series.find(item => item.id === dataset.value);
  if (!current) return;
  replaceOptions(metric, current.columns.map((title, index) => [String(index), title]));
  const days = [...new Set(current.rows.map(([when]) => when.slice(0, 10)))].reverse();
  replaceOptions(date, [["", "All captured dates"], ...days.map(day => [day, day])], presetDate);
  $("context").textContent = current.note;
  $("source").href = current.source;
  $("source").textContent = `${current.publisher} source data`;
  const doi = $("doi");
  doi.hidden = !current.doi;
  if (current.doi) doi.href = "https://doi.org/" + current.doi;
  show();
}

for (const node of [date, metric]) node.addEventListener("change", show);
dataset.addEventListener("change", () => changeSeries());
$("export").addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([csv(selected, current.columns)], { type: "text/csv" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `${current.id}-observations.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
try {
  const result = await fetch(new URL("data/series.json", import.meta.url));
  if (!result.ok) throw new Error("The saved observations could not be loaded.");
  documentData = await result.json();
  replaceOptions(dataset, documentData.series.map(item => [item.id, item.name]), preset.get("series"));
  $("retrieved").textContent = `Source snapshot retrieved ${documentData.captured.slice(0, 10)} UTC.`;
  changeSeries(preset.get("date"));
} catch (error) {
  $("retrieved").textContent = error.message;
}
