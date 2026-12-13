// Flow sign convention throughout: positive leaves the selected region.
export const routes = {
  qc: {name:'Quebec', index:4, field:'QUEBEC', x:18, y:15},
  pe: {name:'PEI', index:2, field:'PEI', x:82, y:15},
  ns: {name:'Nova Scotia', index:3, field:'NOVA_SCOTIA', x:83, y:79},
  me: {name:'N. Maine', index:6, field:'NMISA', x:50, y:86},
  ne: {name:'ISO New England', index:5, field:'ISO_NE', x:17, y:79},
};
export const regions = {
  yt:['Yukon',1,1], nt:['Northwest Territories',2,1], nu:['Nunavut',3,1],
  bc:['British Columbia',1,2], ab:['Alberta',2,2], sk:['Saskatchewan',3,2],
  mb:['Manitoba',4,2], on:['Ontario',4,3], qc:['Quebec',5,2],
  nb:['New Brunswick',5,3], nl:['Newfoundland and Labrador',6,1],
  pe:['Prince Edward Island',6,2], ns:['Nova Scotia',6,3]
};
export const fields = {
  generation:'Total generation', total:'Total receipts',
  from:'Receipts from other provinces', to:'Deliveries to other provinces',
  us:'Deliveries to the United States',
};
export const modes = {nb:'NB • hourly', generation:'Generation', provinces:'Between provinces', us:'Canada–US'};
export const finite = Number.isFinite;

export function monthly(source, region, when) {
  const base = source.history[region]?.[when];
  const detail = source.exchanges[region]?.[when];
  const cell = key => (base?.[fields[key]] ?? detail?.[fields[key]])?.[0] ?? null;
  const generation = cell('generation'), total = cell('total'), from = cell('from'),
    to = cell('to'), usOut = cell('us');
  const usIn = finite(total) && finite(from) && total >= from ? total - from : null;
  // A few historically signed deliveries would make "incoming" misleading.
  const net = (sent,received) => [sent,received].every(x=>finite(x) && x>=0) ? sent-received : null;
  return {generation,total,from,to,usOut,usIn,provinces:net(to,from),us:net(usOut,usIn)};
}

export function hourly(values) {
  const flows = Object.fromEntries(Object.entries(routes).map(([key,r])=>[key,values[r.index] ?? null]));
  function sum(keys) {
    return keys.every(k=>finite(flows[k])) ? keys.reduce((a,k)=>a+flows[k],0) : null;
  }
  return {...flows, provinces:sum(['qc','pe','ns']), us:sum(['me','ne']),
    net:sum(Object.keys(routes)), demand:values[0] ?? null};
}

export function hourDays(rows) {
  const days = new Map();
  // Step in absolute time so both fall-back hours keep their own UTC offset.
  let previous = null;
  function add(stamp, values) {
    const day=stamp.slice(0,10);
    if (!days.has(day)) days.set(day,[]);
    days.get(day).push({stamp, ...hourly(values)});
  }
  for (const [stamp,values] of rows) {
    const t=Date.parse(stamp);
    if (previous !== null && t-previous>3600000 && t-previous<=86400000) {
      const clock=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Moncton',
        year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',
        hourCycle:'h23',timeZoneName:'longOffset'});
      for (let cursor=previous+3600000;cursor<t;cursor+=3600000) {
        const parts=Object.fromEntries(clock.formatToParts(cursor).map(p=>[p.type,p.value]));
        add(parts.year+'-'+parts.month+'-'+parts.day+'T'+parts.hour+':'+parts.minute+parts.timeZoneName.slice(3),[]);
      }
    }
    add(stamp,values);
    previous=t;
  }
  return days;
}

export function monthYears(source) {
  const years=new Map();
  const months = [...new Set(Object.values(source.history).flatMap(m=>Object.keys(m)))].sort();
  for(const stamp of months) {
    const year=stamp.slice(0,4);
    if (!years.has(year)) years.set(year,[]);
    const frame={stamp};
    for (const code of Object.keys(regions)) frame[code]=monthly(source,code,stamp);
    years.get(year).push(frame);
  }
  return years;
}

// Keep observations on the same calendar month when looking across years.
export function seasonHistory(years) {
  const rows = new Map();
  for (const frames of years.values()) for (const f of frames) {
    const key = f.stamp.slice(5);
    if (!rows.has(key)) rows.set(key,[]);
    rows.get(key).push(f);
  }
  return new Map([...rows].sort(([a],[b])=>a.localeCompare(b)));
}

export function netRatio(point, area) {
  const g = point.generation;
  return finite(g) && g>0 && finite(point[area]) ? 100 * point[area] / g : null;
}

export function stats(series) {
  const ix=series.map((v,i)=>i).filter(i=>finite(series[i]));
  const low=ix.reduce((a,i)=>series[i]<series[a]?i:a,ix[0]);
  const high=ix.reduce((a,i)=>series[i]>series[a]?i:a,ix[0]);
  const changes=ix.filter(i=>i>0 && finite(series[i-1]) && series[i]*series[i-1]<0);
  return {low,high,changes,samples:ix.length};
}

export function csv(frames, nb) {
  const rows=nb ?
    [['Atlantic hour','NB demand MW', ...Object.values(routes).map(r=>'to '+r.name+' MW'),'US net MW','Provinces net MW','Combined net MW'],
      ...frames.map(f=>[f.stamp,f.demand,...Object.keys(routes).map(k=>f[k]),f.us,f.provinces,f.net])] :
    [['Month','Area','Generation MWh','Total receipts MWh','Received from provinces MWh','Delivered to provinces MWh','Provinces net MWh','Received from US (derived) MWh','Delivered to US MWh','US net MWh','Provinces net as % of generation','US net as % of generation'],
      ...frames.flatMap(f=>Object.keys(regions).map(k=>{
        const d=f[k];return [f.stamp,regions[k][0],d.generation,d.total,d.from,d.to,d.provinces,d.usIn,d.usOut,d.us,netRatio(d,"provinces"),netRatio(d,"us")];
      }))];
  return rows.map(row=>row.join(',')).join('\r\n')+'\r\n';
}
