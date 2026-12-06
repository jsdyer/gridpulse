import { bill, example, order } from './rates.mjs';

const el = id => document.getElementById(id);
const shifts = [...document.querySelectorAll('[data-time]')];
const names = { network: 'Network', line: 'Line', transformer: 'Transformer' };
const number = n => n.toLocaleString('en-CA', { maximumFractionDigits: 2 });
const money = n => '$' + n.toLocaleString('en-CA', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const node = (tag, text) => Object.assign(document.createElement(tag), { textContent: text });
let time;

function render() {
  for (const button of shifts) button.setAttribute('aria-pressed', Number(button.dataset.time) === time);
  const valid = ['base', 'extra'].every(id => el(id).validity.valid);
  el('total').textContent = valid ? '' : '—';
  el('change').textContent = valid ? '' : 'Enter both loads from 0 to 100,000 MW, with up to three decimal places.';
  for (const id of ['hours','profile','energy','charges','why','feedback']) el(id).replaceChildren();
  for (const button of shifts) button.querySelector('span').textContent = '';
  if (!valid) {
    el('feedback').textContent = el('change').textContent;
    return;
  }
  const inputs = { time, base: el('base').valueAsNumber, extra: el('extra').valueAsNumber,
    line: el('line').checked, transformer: el('transformer').checked };
  const result = bill(inputs);
  const reference = bill({ ...inputs, time: 16 });
  for (const button of shifts) {
    button.querySelector('span').textContent = money(bill({ ...inputs, time: Number(button.dataset.time) }).total);
  }
  const delta = reference.total - result.total;
  el('total').textContent = money(result.total);
  el('change').textContent = time === 16 ? 'At the collective peak. Try another shift.' :
    delta > 0 ? money(delta) + ' less than the 4 pm run.' : 'Same charge as the 4 pm run.';
  el('feedback').textContent = shifts.find(b => Number(b.dataset.time) === time).firstChild.textContent +
    ' · ' + money(result.total) + ' this month';
  el('energy').textContent = result.energy.toLocaleString('en-CA') + ' MWh over 30 days in every shift.';
  for (let hour = 0; hour < 24; hour++) {
    const column = node('span', '');
    const kw = hour === time ? result.peak : inputs.base * 1000;
    column.style.setProperty('--height', 100 * kw / (result.peak || 1) + '%');
    if (hour === time) column.className = 'run';
    column.title = hour + ':00 · ' + number(kw) + ' kW';
    el('hours').append(column);
  }
  el('profile').textContent = 'Gold marks the selected hour (' + (result.peak / 1000).toLocaleString('en-CA') +
    ' MW). All other hours draw ' + inputs.base.toLocaleString('en-CA') + ' MW.';
  for (const [key, label] of Object.entries(names)) {
    const amount = result.charges[key];
    const row = node('div', label);
    row.append(node('strong', money(amount)));
    const bar = node('div', '');
    bar.className = 'bar';
    bar.style.setProperty('--share', 100 * amount / (reference.total || 1) + '%');
    el('charges').append(row, bar, node('small', inputs[key] === false ? 'Service excluded' :
      number(result.demands[key]) + ' kW × ' + money(order[key] / 100) + ' per kW'));
  }
  el('why').textContent = 'Network billing takes the larger of ' + number(result.coincident) +
    ' kW at 4 pm and 85% of the weekday peak (' + number(result.daytime) + ' × 0.85 = ' +
    number(result.floor) + ' kW). Each included connection uses the full ' + number(result.peak) + ' kW peak.';
}

function reset() {
  time = example.time;
  for (const id of ['base','extra']) el(id).value = example[id];
  for (const id of ['line','transformer']) el(id).checked = example[id];
  render();
}
for (const button of shifts) button.addEventListener('click', () => { time = Number(button.dataset.time); render(); });
el('experiment').addEventListener('input', render);
el('reset').addEventListener('click', reset);
el('older').hidden = new Date().getFullYear() <= order.year;
reset();
el('experiment').hidden = false;
