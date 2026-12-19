const $ = selector => document.querySelector(selector);
const stamp = value => new Date(value).toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
const format = (n, precision = 1) => Number.isFinite(n)
  ? n.toLocaleString('en-CA', {maximumFractionDigits:precision}) : '—';
const paired = row => Number.isFinite(row[1]) && Number.isFinite(row[2]);

function add(parent, tag, text, props = {}) {
  const node = Object.assign(document.createElement(tag), {textContent:text}, props);
  parent.append(node);
  return node;
}

async function read(file) {
  try {
    const response = await fetch('../' + file, {cache:'no-cache'});
    if (response.ok) return await response.json();
  } catch { /* A missing file must never appear as an empty successful check. */ }
  return null;
}

function render({rows, labels, summary, compare, peak, title, tick, notes, precision, unit, zone = "UTC", initial}) {
  const panel = $('#panel'), slider = $('#cursor'), svg = $('#trace');
  const heading = $('#columns'), body = $('tbody');
  panel.hidden = false;
  const pairs = rows.filter(paired);
  $('#coverage').textContent = pairs.length + ' paired · ' + rows.length + ' intervals';
  slider.max = rows.length - 1;

  heading.replaceChildren();
  body.replaceChildren();
  for (const label of ['Start (' + zone + ')', ...labels.map(label => label + ' (' + unit + ')'), summary.name]) {
    add(heading, 'th', label, {scope:'col'});
  }
  function difference(row) { return paired(row) ? summary.text(row) : '—'; }
  for (const row of rows) {
    const tr = add(body, 'tr', '');
    for (const field of [title(row), format(row[1], precision), format(row[2], precision), difference(row)]) {
      add(tr, 'td', field);
    }
  }

  const values = rows.flatMap(r => r.slice(1,3)).filter(Number.isFinite);
  const low = Math.floor(Math.min(0, ...values)), high = Math.max(low + 1, Math.ceil(Math.max(0, ...values)));
  function point(tag, props, text = '') {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    Object.entries(props).forEach(([k,v]) => node.setAttribute(k,v));
    node.textContent = text;
    svg.append(node);
    return node;
  }
  const x = i => 60 + (svg.clientWidth - 68) * i / (rows.length-1);
  const y = value => 10 + (svg.clientHeight - 20) * (high - value) / (high - low);
  function plot() {
    svg.replaceChildren();
    for (let i=0; i<=4; i++) {
      const value = low + (high - low) * i/4;
      point('line', {x1:60, x2:svg.clientWidth - 8, y1:y(value), y2:y(value)});
      point('text', {x:54, y:y(value)+4, 'text-anchor':'end'}, format(value, high > 100 ? 0 : 1));
    }
    for (let line=1; line<=2; line++) {
      let d='', connected=false;
      rows.forEach((row, i) => {
        if (Number.isFinite(row[line])) {
          const pos = x(i) + ',' + y(row[line]);
          d += (connected ? 'L' : 'M') + pos;
          if (!connected) d += 'l0.01,0';
          connected = true;
        } else connected = false;
      });
      point('path', {class:'s'+(line-1), d});
    }
    const axis = $('#axis');
    axis.replaceChildren();
    const steps = svg.clientWidth < 470 ? 2 : 4;
    for (let i=0; i<=steps; i++) add(axis, 'span', tick(rows[Math.round((rows.length-1)*i/steps)]));
    mark(Number(slider.value));
  }

  function mark(i) {
    svg.querySelectorAll('.marker').forEach(item => item.remove());
    point('line', {class:'marker', x1:x(i), x2:x(i), y1:0, y2:svg.clientHeight, style:'stroke:var(--ink);stroke-dasharray:3 4'});
    for (const line of [1,2]) {
      const value = rows[i][line];
      if (Number.isFinite(value)) point('circle', {class:'marker s'+(line-1), cx:x(i), cy:y(value), r:5});
    }
  }

  function select(i) {
    slider.value = Math.min(rows.length-1, Math.max(0,i));
    i = Number(slider.value);
    const row = rows[i], when = title(row);
    $('#when').textContent = when;
    const cards = $('#values');
    cards.replaceChildren();
    const numbers = labels.map((label, line) => Number.isFinite(row[line+1])
      ? format(row[line+1],precision) + ' ' + unit : 'No reading');
    numbers.push(difference(row));
    [...labels, summary.name].forEach((name, j) => add(add(cards, 'div', name), 'strong', numbers[j]));
    slider.setAttribute('aria-valuetext', [when, ...numbers].join(' · '));
    $('#notes').textContent = notes(row);
    $('#back').disabled = !i;
    $('#forward').disabled = i === rows.length - 1;
    mark(i);
  }

  const jump = (button, score) => {
    const picks = rows.filter(row => Number.isFinite(score(row)));
    button.disabled = !picks.length;
    if (picks.length) {
      const best = picks.reduce((a,b) => score(a) >= score(b) ? a : b);
      button.onclick = () => select(rows.indexOf(best));
    }
  };
  jump($('#peak'),peak);
  jump($('#compare'),compare);
  $('#latest').disabled = !pairs.length;
  const last = pairs.length ? rows.indexOf(pairs.at(-1)) : rows.findLastIndex(row => row.slice(1,3).some(Number.isFinite));
  $('#latest').onclick = () => select(last);
  $('#back').onclick = () => select(Number(slider.value)-1);
  $('#forward').onclick = () => select(Number(slider.value)+1);
  slider.oninput = () => select(Number(slider.value));
  svg.onclick = event => select(Math.round((event.clientX - svg.getBoundingClientRect().left - 60)
    * (rows.length-1)/(svg.clientWidth-68)));
  window.onresize = plot;
  select(initial ?? last);
  plot();
}

export {add, format, paired, read, render, stamp};
