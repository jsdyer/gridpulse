import {add, format, paired, read, render, stamp} from '../power-chart.mjs';
const $ = selector => document.querySelector(selector);
const date = value => new Date(value);
const short = value => date(value).toLocaleDateString('en-GB', { day:'numeric', month:'short', timeZone:'UTC' });
const full = value => date(value).toLocaleDateString('en-GB', { day:'numeric', month:'long', year:'numeric', timeZone:'UTC' });
const messages = {
  missing:'credential missing', rejected:'credential rejected', quota:'request limit reached',
  upstream:'provider unavailable', invalid:'response failed validation', pending:'check pending'
};

async function load(sources) {
  const [checks, ...samples] = await Promise.all([read('api-health.json'), ...sources.map(s => read(s.file))]);
  const health = $('#health');
  health.replaceChildren();
  return sources.map(({file, label, key, valid}, i) => {
    const snapshot = samples[i];
    const usable = snapshot && Number.isFinite(Date.parse(snapshot.captured))
      && Array.isArray(snapshot.rows) && snapshot.rows.length && valid(snapshot);
    const check = Array.isArray(checks) && checks.find(item => item.key === key);
    let info = messages[check?.status] || 'check unavailable';
    const checkTime = Date.parse(check?.checkedAt);
    if (check?.status === 'ok' && Number.isFinite(checkTime)) {
      info = Date.now() - checkTime > 40 * 3600000 ? 'check overdue'
        : check.lastSuccessAt !== snapshot?.captured ? 'capture and check do not match' : '';
    }
    const timed = info && Number.isFinite(checkTime) ? ' · checked ' + stamp(checkTime) : '';
    const retained = usable ? ' · saved ' + stamp(snapshot.captured) : ' · no validated file available';
    add(health, 'p', label + (info ? ' · ' + info : '') + timed + retained,
        {className:info || !usable ? 'error' : ''});
    if (!usable) return null;
    add($('#downloads'), 'a', label + ' data (JSON)', {href:'../' + file, download:file});
    $('#downloads').append('  ');
    return snapshot;
  });
}

const [file] = await load([{
  label:'Fingrid', key:'FINGRID_API_KEY', file:'fingrid.json',
  valid: sample => sample.rows.length === 672 && sample.rows.every(([start,wind,demand],i) =>
    Date.parse(start) === Date.parse(sample.rows[0][0]) + i*900000
    && (wind === null || Number.isFinite(wind) && wind >= 0)
    && (demand === null || Number.isFinite(demand) && demand > 0))
}]);
if (file) {
  const share = row => paired(row) ? row[1] / row[2] * 100 : null;
  render({
    rows:file.rows, labels:['Wind output', 'Consumption'], precision:2, unit:'MW',
    title:row => full(row[0]) + ' · ' + row[0].slice(11,16) + ' UTC',
    notes:row => paired(row) ? 'Wind generation divided by consumption in this quarter-hour.'
      : 'The source is missing a reading. A gap has no ratio.',
    tick:row => short(row[0]),
    peak:row => row[1], compare: share,
    summary:{name:'Wind / use', text:row => format(share(row)) + '%'}
  });
}
