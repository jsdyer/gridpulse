import {windCSV, closestWind, comparable, gap, lastYear, periods, pick, reading, years} from './mix.mjs';

const id = name => document.getElementById(name);
const make = (tag, text) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
};
const fmt = v => v > 0 && v < .01 ? '<0.01' : v.toLocaleString('en-CA', {maximumFractionDigits:2});
const long = stamp => stamp.length === 4 ? stamp :
  new Date(stamp + '-01T12:00:00Z').toLocaleDateString('en-CA', {month:'long', year:'numeric', timeZone:'UTC'});
const display = (v, unit) => v ? fmt(v[unit]) + (unit === 'share' ? '%' : ' GWh') : '—';
const change = (amount, unit) => fmt(amount) + (unit === 'share'
  ? (amount === 1 ? ' percentage point' : ' percentage points') : ' GWh');

function start({places, checked_at}) {
  const query = new URLSearchParams(location.search);
  const fields = ['area', 'left', 'right', 'fuel', 'range', 'unit', 'partner'];
  const {ca, es, br} = places;
  const domestic = Object.keys(places).filter(code => !places[code].editions);
  const foreign = Object.keys(places).filter(code => places[code].editions);
  for (const selector of ['left', 'right']) {
    for (const code of foreign) id(selector).add(new Option(places[code].name.split(' · ')[0], code));
  }
  const regions = Object.fromEntries(domestic.filter(code => code !== 'ca').map(code => [code, places[code]]));
  for (const code of foreign) {
    if (Object.values(places[code].months).some(m => Number.isFinite(m.offshore) && Number.isFinite(m.onshore))) {
      id('partner').add(new Option(places[code].name, code));
    }
  }
  id('left').value = 'es';
  id('right').value = 'br';
  const calendar = years(Object.values(places));
  for (const code of domestic) id('area').add(new Option(places[code].name, code));
  for (const year of calendar.slice().reverse()) id('range').add(new Option(year + ' monthly', year));
  id('range').add(new Option('Full years', 'years'));
  const overlap = Object.keys(ca.months).filter(d => es.months[d] && br.months[d]).sort().at(-1);
  id('range').value = overlap.slice(0, 4);
  for (const name of fields) {
    if ([...id(name).options].some(o => o.value === query.get(name))) id(name).value = query.get(name);
    id(name).addEventListener('change', () => {
      if (id('left').value === id('right').value) {
        const other = name === 'left' ? 'right' : 'left';
        id(other).value = previous[name];
      }
      draw();
    });
  }
  if (id('left').value === id('right').value) id('right').value = foreign.find(code => code !== id('left').value);
  let previous;
  function example(left, right, fuel) {
    id('left').value = left;
    id('right').value = right;
    id('fuel').value = fuel;
    id('range').value = fuel === 'solar' ? overlap.slice(0, 4) : 'years';
    if (fuel === 'split') id('partner').value = left;
    id('unit').value = 'share';
    selected = null;
    draw();
  }
  id('northern').addEventListener('click', () => example('dk', 'de', 'wind'));
  id('coastal').addEventListener('click', () => example('dk', 'de', 'split'));
  id('match').addEventListener('click', () => {
    id('area').value = id('match').value;
    draw();
    id('picked').focus({preventScroll:true});
    id('picked').scrollIntoView({block:'center'});
  });
  id('seasons').addEventListener('click', () => example('es', 'br', 'solar'));
  id('ca-date').textContent = 'Checked ' + ca.checked + '.';
  id('checked').textContent = 'Collection checked ' + checked_at.slice(0, 10) + ' UTC. The monthly job revisits the current and previous years.';
  let selected = query.get('when');

  function draw() {
    const state = Object.fromEntries(fields.map(name => [name, id(name).value]));
    previous = state;
    const {area, left, right, fuel, range, unit, partner} = state;
    const split = fuel === 'split';
    id('left').parentElement.hidden = id('right').parentElement.hidden = split;
    id('partner').parentElement.hidden = id('wind-note').hidden = !split;
    const keys = split ? [area, partner, partner] : [area, left, right];
    const groups = keys.map(k => places[k]);
    const names = split
      ? [places[area].name + ' · all wind', places[partner].name + ' · onshore', places[partner].name + ' · offshore']
      : groups.map(p => p.name);
    const title = split ? 'Wind' : id('fuel').selectedOptions[0].text;
    const topic = title + (unit === 'share' ? ' share of generation' : ' output (GWh)');
    const fuels = split ? ['wind', 'onshore', 'offshore'] : [fuel, fuel, fuel];
    const rows = periods(groups, range, fuels);
    const params = split ? {area, fuel, partner, range, unit} : {area, left, right, fuel, range, unit};
    id('download').hidden = !split || !rows.length;
    if (split && rows.length) {
      id('download').href = 'data:text/csv;charset=utf-8,' + encodeURIComponent(windCSV(rows, names, groups));
      id('download').download = ['grid-pulse', area, partner, 'wind', range].join('-') + '.csv';
    } else id('download').removeAttribute('href');
    id('neighbour').hidden = true;
    const annual = range === 'years';
    const yearsShown = annual ? calendar : [range];
    const solar = ['pv', 'thermal_solar'];
    const parts = ['total', ...({solar, both: ['wind', ...solar]}[fuel] ?? [fuel])];
    const esUpdates = yearsShown.flatMap(y => parts.map(k => es.editions[y]?.updated[k])).filter(Boolean).sort();
    id('break').hidden = !annual && range > '2016';
    id('dk-break').hidden = !keys.includes('dk') || !rows.some(row => row.stamp >= (annual ? '2026' : '2026-09'));
    for (const code of ['dk', 'de']) {
      const checks = yearsShown.map(y => places[code].editions[y]?.checked).filter(Boolean).sort();
      id(code + '-date').textContent = checks.length ? 'Latest check for this view ' + checks.at(-1) + '.' : '';
    }
    const brChecks = yearsShown.map(y => br.editions[y]?.checked).filter(Boolean).sort();
    id('es-date').textContent = esUpdates.length ? 'Latest source update for this view ' + esUpdates.at(-1) + '.' : '';
    id('br-date').textContent = brChecks.length ? 'Latest check for this view ' + brChecks.at(-1) + '.' : 'Full hourly inputs begin in July 2015.';
    id('topic').textContent = topic + ' · ' + (annual && rows.length ? rows[0].stamp + '–' + rows.at(-1).stamp : range);
    id('key').replaceChildren(...names.map((name, i) => {
      const label = make('span', name);
      label.dataset.slot = i;
      return label;
    }));
    const peak = Math.max(...rows.flatMap(r => r.values.map(v => v?.[unit] ?? 0)));
    const step = 10 ** Math.max(-1, Math.floor(Math.log10(peak || 1)) - 1) * 5;
    const max = Math.ceil((peak || 1) / step) * step;
    id('scale').textContent = 'Scale from 0 to ' + fmt(max) + (unit === 'share' ? '%' : ' GWh');
    id('bars').classList.toggle('years', annual);
    id('bars').replaceChildren();
    id('rows').replaceChildren();
    id('head').replaceChildren();
    const head = make('tr');
    for (const text of [annual ? 'Year' : 'Month', ...names]) head.append(make('th', text));
    id('head').append(head);
    id('caption').textContent = id('topic').textContent;
    const shared = rows.filter(row => row.values.every(Boolean));
    id('coverage').textContent = shared.length
      ? 'Latest ' + (annual ? 'year' : 'month') + ' with all three values in this view · ' + long(shared.at(-1).stamp) + '.'
      : 'No period here has all three readings. Try a more recent year or another source.';
    for (const row of rows) {
      const {stamp, values} = row;
      const button = make('button');
      const bars = make('span');
      const tr = make('tr');
      tr.append(make('th', long(stamp)));
      const label = [long(stamp)];
      for (const [i, v] of values.entries()) {
        const bar = make('i');
        bar.dataset.slot = i;
        if (v && v[unit] > 0) bar.style.height = (100 * v[unit] / max) + '%';
        else {
          bar.className = v ? 'zero' : 'missing';
          bar.textContent = v ? '•' : '–';
        }
        bars.append(bar);
        tr.append(make('td', display(v, unit)));
        label.push(names[i] + ' ' + (v ? display(v, unit) : 'unavailable'));
      }
      button.type = 'button';
      button.setAttribute('aria-label', label.join(', '));
      button.title = label.join(' · ');
      const tick = make('span', annual ? stamp.slice(2) : long(stamp).slice(0, 3));
      if (annual) tick.dataset.prefix = stamp.slice(0, 2);
      button.append(bars, tick);
      button.addEventListener('click', () => inspect(row));
      id('bars').append(button);
      id('rows').append(tr);
    }

    function inspect({stamp, values}) {
      selected = stamp;
      rows.forEach((row, i) => {
        const active = row.stamp === stamp;
        id('bars').children[i].setAttribute('aria-pressed', String(active));
        id('rows').children[i].classList.toggle('active', active);
      });
      id('picked').textContent = long(stamp);
      const spread = gap(values, unit);
      id('takeaway').textContent = !spread ? 'Only available readings are shown for this period.'
        : spread.delta === 0 ? 'All three reported the same value.'
        : names[spread.top] + ' had the highest ' + topic.split(' (')[0].toLowerCase() +
          ', ' + change(spread.delta, unit) + ' above ' + names[spread.bottom] + '.';
      id('numbers').replaceChildren(...values.map((v, i) => {
        const panel = make('div');
        panel.dataset.slot = i;
        panel.append(make('b', names[i]), make('strong', v ? display(v, unit) : 'No complete reading'));
        if (!v) return panel;
        const before = !comparable(keys[i], stamp, i === 0) ? null :
          reading(groups[i].months, lastYear(stamp), fuels[i]);
        const parts = fmt(v.gwh) + ' of ' + fmt(v.total) + ' GWh';
        panel.append(make('small', parts + (unit === 'share' ? '' : ' (' + display(v, 'share') + ')')));
        if (before) {
          const delta = v[unit] - before[unit];
          const word = delta === 0 ? 'Unchanged' : (delta > 0 ? 'Up ' : 'Down ') + change(Math.abs(delta), unit);
          panel.append(make('small', word + ' from ' + long(lastYear(stamp))));
        }
        const source = make('a', 'Source · ' + stamp.slice(0,4));
        const edition = groups[i].editions?.[stamp.slice(0, 4)];
        source.href = edition?.url || groups[i].source;
        if (keys[i] === 'dk') source.textContent += ' (CSV)';
        source.referrerPolicy = 'no-referrer';
        panel.append(source);
        return panel;
      }));
      if (split) {
        const offshore = values[2];
        const grid = places[partner].name;
        const all = reading(places[partner].months, stamp, 'wind');
        if (offshore && all?.gwh > 0) {
          id('takeaway').textContent = 'Offshore turbines produced ' + fmt(100 * offshore.gwh / all.gwh)
            + '% of the wind power in ' + grid + ', or ' + display(offshore, 'share') + ' of all its electricity generation.';
        }
        const nearest = closestWind(regions, stamp, offshore, unit);
        id('neighbour').hidden = !nearest;
        if (nearest) {
          const {matches, count} = nearest;
          const labels = matches.map(m => m.name + ' (' + display(m.value, unit) + ')');
          const kind = unit === 'share' ? 'share' : 'output';
          id('nearest').textContent = labels.join(', ') + (matches.length === 1 ? ' was' : ' were')
            + ' closest to ' + grid + '’s offshore wind ' + kind + ' of ' + display(offshore, unit)
            + ' in ' + long(stamp) + '. We compared all wind in ' + count
            + (count === 1 ? ' Canadian region.' : ' provinces and territories with readings.');
          id('match').hidden = matches.some(m => m.code === area);
          id('match').textContent = 'Show ' + matches[0].name;
          id('match').value = matches[0].code;
        }
      }
      const german = keys.includes('de') && places.de.editions[stamp.slice(0, 4)]?.inputs;
      id('inputs').hidden = !german;
      id('files').replaceChildren();
      if (german) {
        id('input-title').textContent = 'Germany · SMARD monthly files for ' + stamp.slice(0,4);
        for (const [label, url] of Object.entries(german)) {
          const link = make('a', label);
          link.href = url;
          link.referrerPolicy = 'no-referrer';
          id('files').append(link);
        }
      }
      const next = '?' + new URLSearchParams({...params, when:stamp});
      history.replaceState(null, '', next);
      id('share').href = next;
    }
    const target = selected && annual ? selected.slice(0, 4) :
      selected?.length === 7 ? range + selected.slice(4) : selected;
    if (rows.length) {
      inspect(pick(rows, target));
    } else {
      id('picked').textContent = 'No complete readings in this selection.';
      id('numbers').replaceChildren();
      id('inputs').hidden = true;
      id('takeaway').textContent = '';
      const next = '?' + new URLSearchParams(params);
      history.replaceState(null, '', next);
      id('share').href = next;
    }
  }
  draw();
  id('status').textContent = '';
  id('explorer').hidden = false;
}

fetch('./series.json').then(response => {
  if (!response.ok) throw new Error('Series unavailable');
  return response.json();
}).then(start).catch(() => {
  id('status').textContent = 'The comparison could not load. Reload the page or open the monthly inputs below.';
});
