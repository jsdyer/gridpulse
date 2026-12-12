import {availableDays, closestDay, readings} from './load-model.mjs';

const $ = id => document.getElementById(id);
const query = new URLSearchParams(location.search);
const labels = {load: 'Demand', forecast: 'Day-ahead forecast'};
const areas = {load: 'countries', forecast: 'bidding zones'};
const format = new Intl.NumberFormat('en-CA', {maximumFractionDigits: 1});
const hour = h => String(h).padStart(2, '0') + ':00';
const cache = new Map();
let catalog, dates, records, lines, revision = 0, csvURL;
const relative = () => $('scale').value === 'peak' && Boolean($('compare').value);
const comparingDays = () => $('compare').value === 'same';

async function load(file) {
  if (cache.has(file)) return cache.get(file);
  const response = await fetch('../captures/' + file + '.json');
  if (!response.ok) throw new Error('No saved file');
  const data = await response.json();
  cache.set(file, data);
  return data;
}

function choices(id, options, requested, fallback) {
  const select = $(id);
  select.replaceChildren(...options.map(([value, name]) => new Option(name, value)));
  select.value = options.some(([value]) => value === requested) ? requested : fallback;
}

function places(first, second, requestedKind) {
  const kind = $('kind').value;
  const options = Object.entries(catalog[kind]).map(([code, info]) => [code, info.name]);
  $('area-label').textContent = kind === 'load' ? 'Country' : 'Bidding zone';
  choices('area', options, first, catalog[kind].NL ? 'NL' : options[0][0]);
  choices('compare', [['', 'No comparison'], ['same', 'Another date'],
    ...options.filter(([code]) => code !== $('area').value)], second, '');
  const changed = (requestedKind && requestedKind !== kind) || (first && first !== $('area').value)
    || (second && second !== $('compare').value);
  $('changed').hidden = !changed;
  $('changed').textContent = changed ? 'The two series cover different areas. The available selection is shown above.' : '';
}

function reportError() {
  $('results').hidden = true;
  $('message').hidden = false;
  $('message').textContent = 'These readings could not be loaded. Try another selection or refresh the page.';
}

async function selectData(day, other) {
  const current = ++revision;
  const kind = $('kind').value;
  const codes = [$('area').value];
  if ($('compare').value && !comparingDays()) codes.push($('compare').value);
  $('results').hidden = true;
  $('availability').textContent = '';
  $('notice').textContent = 'Loading readings…';
  $('other-wrap').hidden = !comparingDays();
  $('scale-wrap').hidden = !$('compare').value;
  dates = [];
  for (const id of ['day', 'other', 'previous', 'next']) $(id).disabled = true;
  try {
    const data = await Promise.all(codes.map(code => load('europe-' + kind + '-' + code)));
    if (current !== revision) return;
    if (data.some((r, i) => r.area !== codes[i] || r.unit !== 'MW')) throw new Error('Mismatched area');
    records = data;
    dates = availableDays(records[0].days, records[1]?.days);
    $('message').hidden = true;
    if (!dates.length) {
      $('notice').textContent = 'These areas have no complete dates in common. Choose another comparison.';
      return;
    }
    $('availability').textContent = dates.length + (records.length === 2 ? ' shared' : '') +
      ' complete days from ' + dates[0] + ' to ' + dates.at(-1) + '. Hours begin in UTC.';
    for (const id of ['day', 'other']) {
      $(id).min = dates[0];
      $(id).max = dates.at(-1);
      $(id).disabled = false;
    }
    showDay(day, other);
  } catch {
    if (revision === current) reportError();
  }
}

function showDay(day, other) {
  if (!dates.length) return;
  const selected = closestDay(dates, day);
  const index = dates.indexOf(selected);
  const previousWeek = dates[index - 7] || dates[0];
  $('day').value = selected;
  $('other').value = closestDay(dates, other || (previousWeek === selected ? dates.at(-1) : previousWeek));
  $('previous').disabled = index === 0;
  $('next').disabled = index === dates.length - 1;
  $('notice').textContent = (day && day !== selected) || (comparingDays() && other && other !== $('other').value)
    ? 'The requested date has gaps or falls outside this selection. Showing the closest complete date.'
    : comparingDays() && $('other').value === selected ? 'Choose a different second date to see a change.' : '';
  const kind = $('kind').value;
  const selectedRecords = comparingDays() ? [records[0], records[0]] : records;
  lines = selectedRecords.map((record, i) => {
    const date = comparingDays() && i ? $('other').value : selected;
    const name = catalog[kind][record.area].name;
    return {...readings(record, date, relative()), name, date,
      label: name + ' · ' + date, color: i ? 'var(--second)' : 'var(--first)'};
  });
  $('results').hidden = false;
  $('legend').replaceChildren(...lines.map(line => {
    const text = document.createElement('span');
    text.textContent = line.label;
    text.style.color = line.color;
    return text;
  }));
  const subject = kind === 'load' ? 'Demand' : 'Forecast demand';
  $('takeaway').textContent = lines.map(line => subject + ' in ' + (line.name === 'Netherlands' ? 'the Netherlands' : line.name) +
    (comparingDays() ? ' on ' + line.date : '') + ' peaked at ' + hour(line.peakHour) +
    ' UTC (' + format.format(line.peak) + ' MW).').join(' ') +
    (relative() ? ' Each line reaches 100% at its own peak, so you can compare timing across grids of different sizes.' : '');
  $('checked').textContent = records.map(record => catalog[kind][record.area].name +
    ' checked ' + record.checked + ' UTC').join(' · ');
  $('source').textContent = (kind === 'load' ?
    'Fraunhofer ISE Energy-Charts.info publishes load by country. Coverage varies by grid.' +
    (records.some(r => r.area === 'NL') ? ' The Dutch series includes adjustments using Statistics Netherlands data.' : '') :
    'ENTSO-E Transparency Platform 6.1.b shows expected electricity demand for the next day. These are forecasts. A bidding zone can cover part of a country or span several countries.') +
    ' CoolCode averages the reported intervals for each hour in megawatts (MW) and skips incomplete days. CC BY 4.0.';
  renderGraph();
  table();
  inspect();
}

function svg(tag, attrs, text = '') {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.textContent = text;
  return node;
}

function renderGraph() {
  const graphic = $('graphic');
  const width = Math.max(220, graphic.clientWidth);
  const height = width > 540 ? 250 : 212;
  const left = relative() ? 42 : 58, right = width - 24, top = 23, bottom = height - 30;
  const x = i => left + i * (right - left) / 23;
  const values = lines.flatMap(line => line.values);
  const high = Math.max(...values), low = Math.min(...values);
  const step = relative() ? 20 : 10 ** Math.max(0, Math.floor(Math.log10(high - low || 1)) - 1);
  const ceiling = relative() ? 100 : Math.ceil(high / (4 * step)) * 4 * step;
  const floor = relative() ? 0 : Math.max(0, Math.floor((low - step) / (4 * step)) * 4 * step);
  const y = value => bottom - (value - floor) * (bottom - top) / (ceiling - floor);
  const chart = svg('svg', {viewBox: '0 0 ' + width + ' ' + height, role: 'img',
    'aria-label': labels[$('kind').value] + ' by UTC hour for ' + lines.map(l => l.label).join(' and ') +
      (relative() ? ', as a percentage of daily peak' : ', megawatts')});
  chart.append(svg('text', {x: 0, y: 11}, relative() ? '% peak' : 'MW'));
  for (let i = 0; i <= 4; i++) {
    const value = floor + (ceiling - floor) * i / 4;
    chart.append(svg('line', {x1: left, x2: right, y1: y(value), y2: y(value), stroke: 'var(--line)', opacity: 0.5}),
      svg('text', {x: left - 6, y: y(value) + 4, 'text-anchor': 'end'}, format.format(value)));
  }
  for (const i of (width < 480 ? [0, 8, 16, 23] : [0, 4, 8, 12, 16, 20, 23])) {
    chart.append(svg('text', {x: x(i), y: height - 8, 'text-anchor': 'middle'}, hour(i)));
  }
  lines.forEach((line, i) => chart.append(svg('polyline', {fill: 'none', stroke: line.color,
    'stroke-width': 3, 'stroke-dasharray': i ? '7 4' : 'none', 'stroke-linejoin': 'round',
    points: line.values.map((v, j) => x(j) + ',' + y(v)).join(' ')})));
  const cursor = svg('g', {});
  chart.append(cursor);
  graphic.replaceChildren(chart);
  function point(event) {
    const box = chart.getBoundingClientRect();
    const i = Math.round((((event.clientX - box.left) * width / box.width) - left) * 23 / (right - left));
    if (i >= 0 && i <= 23 && i !== Number($('time').value)) {
      $('time').value = i;
      inspect();
    }
  }
  chart.addEventListener('pointerdown', point);
  chart.addEventListener('pointermove', event => { if (event.pointerType === 'mouse' || event.buttons) point(event); });
  $('time').oninput = inspect;
  function drawCursor() {
    const h = Number($('time').value);
    cursor.replaceChildren(svg('line', {x1:x(h), x2:x(h), y1:top, y2:bottom, stroke:'var(--ink)', opacity:0.55}),
      ...lines.map(line => svg('circle', {cx:x(h), cy:y(line.values[h]), r:5, fill:line.color, stroke:'var(--surface)'})));
  }
  paintHour = drawCursor;
  drawCursor();
}

let paintHour;
function inspect() {
  paintHour();
  const h = Number($('time').value);
  $('time').setAttribute('aria-valuetext', hour(h) + ' UTC');
  $('reading').textContent = hour(h) + ' UTC · ' + lines.map(l => (comparingDays() ? l.date : l.name) +
    ' ' + format.format(l.mw[h]) + ' MW' + (relative() ? ' (' + format.format(l.values[h]) + '%)' : '')).join(' · ');
  const params = new URLSearchParams({kind:$('kind').value, area:$('area').value, date:$('day').value, hour:h});
  if ($('compare').value) params.set('compare', $('compare').value);
  if (comparingDays()) params.set('other', $('other').value);
  if (relative()) params.set('scale', 'peak');
  $('share').href = '?' + params;
}

function table() {
  const rows = [['Hour (UTC)', ...lines.map(line => line.label + ' (MW)')],
    ...Array.from({length:24}, (_, h) => [hour(h), ...lines.map(line => line.mw[h])])];
  $('hours').replaceChildren(...rows.map((row, i) => {
    const tr = document.createElement('tr');
    row.forEach((v, j) => {
      const td = document.createElement(i && j ? 'td' : 'th');
      if (!i || !j) td.scope = i ? 'row' : 'col';
      td.textContent = typeof v === 'string' ? v : format.format(v);
      tr.append(td);
    });
    return tr;
  }));
  if (csvURL) URL.revokeObjectURL(csvURL);
  const provider = $('kind').value === 'load' ? 'Fraunhofer ISE Energy-Charts.info' : 'ENTSO-E Transparency Platform 6.1.b';
  const csv = rows.map((row, i) => i ? [...row, provider, 'CC BY 4.0', 'CoolCode hourly averages']
    : [...row, 'Source', 'License', 'Transformation']).map(row => row.map(v => '"' + String(v).replaceAll('"', '""') + '"').join(',')).join('\r\n');
  csvURL = URL.createObjectURL(new Blob([csv], {type:'text/csv'}));
  $('download').href = csvURL;
  $('download').download = 'grid-pulse-' + $('kind').value + '-' + $('day').value + '.csv';
}

try {
  catalog = await load('europe');
  const options = Object.keys(labels).filter(k => Object.keys(catalog[k]).length)
    .map(k => [k, labels[k] + ' · ' + Object.keys(catalog[k]).length + ' ' + areas[k]]);
  choices('kind', options, query.get('kind'), options[0][0]);
  places(query.get('area'), query.get('compare'), query.get('kind'));
  if (query.get('scale') === 'peak') $('scale').value = 'peak';
  if (/^([01]?\d|2[0-3])$/.test(query.get('hour'))) $('time').value = query.get('hour');
  $('europe').hidden = false;
  for (const id of ['kind', 'area', 'compare']) $(id).onchange = () => {
    $('changed').hidden = true;
    if (id !== 'compare') places($('area').value, $('compare').value);
    selectData($('day').value, comparingDays() && id !== 'compare' ? $('other').value : '');
  };
  for (const id of ['day', 'other', 'scale']) $(id).onchange = () => showDay($('day').value, $('other').value);
  $('previous').onclick = () => showDay(dates[dates.indexOf($('day').value) - 1], $('other').value);
  $('next').onclick = () => showDay(dates[dates.indexOf($('day').value) + 1], $('other').value);
  new ResizeObserver(() => { if (!$('results').hidden) renderGraph(); }).observe($('graphic'));
  await selectData(query.get('date'), query.get('other'));
} catch {
  reportError();
}
