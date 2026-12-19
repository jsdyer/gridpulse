import { add, format, paired, read, render, stamp } from '../power-chart.mjs';
import { localDay, localStamp, localTime, name, pair, peak, valid } from './series.mjs';

const $ = selector => document.querySelector(selector);
const health = $('#health');
const reasons = {
  missing:'a credential is missing', rejected:'access was rejected', pending:'the check is pending',
  quota:'request limit reached', upstream:'service unavailable', invalid:'response failed validation'
};

async function load() {
  const checks = await read('api-health.json');
  const pairChecks = ['RTE_CLIENT_ID', 'RTE_CLIENT_SECRET'].map(key =>
    Array.isArray(checks) && checks.find(r => r?.key === key));
  const [id, secret] = pairChecks;
  const when = Date.parse(id?.checkedAt);
  const same = Number.isFinite(when) && id?.checkedAt === secret?.checkedAt &&
    id?.lastSuccessAt === secret?.lastSuccessAt;
  const both = same && pairChecks.every(row => row?.status === 'ok');
  const issue = pairChecks.some(row => row?.status === 'missing') ? 'missing'
    : pairChecks.find(row => row?.status !== 'ok')?.status;
  const primary = pairChecks.some(row => row?.lastSuccessAt) ? await read('rte.json') : null;
  let problem = '';
  if (!same) problem = 'the check is unavailable or incomplete';
  else if (!both) problem = reasons[issue] || 'the check failed';
  else if (!valid(primary)) problem = 'the saved file is unavailable';
  else if (primary.captured !== id.lastSuccessAt || id.lastSuccessAt !== id.checkedAt)
    problem = 'the saved file and receipt differ';
  else if (Date.now()-when > 42*3600000) problem = 'the check is overdue';

  const backup = problem ? await read('eco2mix.json') : null;
  const usePublic = valid(backup) && (!valid(primary) || backup.day > primary.day);
  const sample = usePublic ? backup : primary;
  health.replaceChildren();
  if (problem) {
    const note = usePublic ? ' Showing RTE’s separate éCO2mix series.' :
      valid(sample) ? ' Showing the last validated capture.' : '';
    add(health, 'p', 'Actual Generation API · ' + problem +
      (same ? ' · checked ' + stamp(when) : '') + '.' + note, {className:'error'});
  }
  if (!valid(sample)) {
    add(health, 'p', 'No validated French readings are available. See the sources below.', {className:'error'});
    return;
  }
  if (Date.now()-Date.parse(sample.captured) > 42*3600000)
    add(health, 'p', 'This saved day has not refreshed in over 42 hours.', {className:'error'});
  const source = usePublic ? 'RTE éCO2mix' : 'RTE Actual Generation';
  const file = usePublic ? 'eco2mix.json' : 'rte.json';
  $('#period').textContent = localDay(sample.rows[0][0]);
  $('#edition').textContent = source + ' · ' + sample.step + '-minute ' +
    (usePublic ? 'snapshots' : 'averages') + ' · saved ' + stamp(sample.captured);
  add($('#downloads'), 'a', 'Download ' + source + ' for ' + sample.day + ' (JSON)',
    {href:'../'+file, download:file});
  draw(sample);
}

function draw(sample) {
  const first = $('#first'), second = $('#second');
  for (const menu of [first,second]) {
    for (const code of [...sample.types].sort((a,b) => name(a).localeCompare(name(b)))) {
      add(menu,'option',name(code),{value:code});
    }
  }
  first.value = 'SOLAR';
  second.value = sample.types.includes('WIND_ONSHORE') ? 'WIND_ONSHORE' : 'NUCLEAR';
  function compare() {
    for (const [menu, other] of [[first,second], [second,first]]) {
      for (const option of menu.options) option.disabled = option.value === other.value;
    }
    const rows = pair(sample, first.value, second.value);
    const labels = [name(first.value),name(second.value)];
    $('#peak').textContent = 'Peak · '+labels[0];
    $('#compare').textContent = 'Peak · '+labels[1];
    $('#trace').setAttribute('aria-label', labels[0]+' (solid) and '+labels[1]+' (dashed), in megawatts');
    render({
      rows, labels, precision:1, unit:'MW', initial:peak(rows,1), zone:'Paris',
      title:row => localStamp(row[0]), tick:row => localTime(row[0]),
      peak:row => row[1], compare:row => row[2],
      summary:{name:'First minus second', text:row => format(row[1] - row[2])+' MW'},
      notes:row => !paired(row) ? 'One reading is missing. No difference can be calculated.'
        : row[1] === row[2] ? 'The two readings match at this time.'
        : labels[row[1] > row[2] ? 0 : 1]+' is higher by '+format(Math.abs(row[1] - row[2]))+' MW.'
    });
  }
  first.onchange = second.onchange = compare;
  compare();
}

await load();
