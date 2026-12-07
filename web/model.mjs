export function dayRows(series, date) {
  return !date ? series.rows : series.rows.filter(([when]) => when.startsWith(date));
}

export function extent(rows, column) {
  const values = rows.map(([, values]) => values[column]).filter(Number.isFinite);
  if (!values.length) return null;
  return { min: Math.min(...values), max: Math.max(...values), count: values.length };
}

export function chartTime(label) {
  if (/^\d{4}-\d{2}$/.test(label)) return Date.parse(label+"-01T00:00:00Z");
  const hourEnding = /^(\d{4}-\d{2}-\d{2}) HE (\d{2})$/.exec(label);
  if (hourEnding) return Date.parse(hourEnding[1] + "T00:00:00Z") + Number(hourEnding[2]) * 3600000;
  // Operator local labels are plotted on their stated clock axis.
  return Date.parse(/[Zz]|[+-]\d{2}:\d{2}$/.test(label) ? label : label + "Z");
}

// Shape-preserving cubic Hermite segments in elapsed time. Limit both controls
// to the interval between adjacent observations, including at local extrema.
export function readingCurve(rows, column) {
  const points=rows.map(([label,v])=>[chartTime(label),v[column]]);
  const steps=[];
  for(let i=1;i<points.length;i++){
    const dt=points[i][0]-points[i-1][0];
    if(dt>0) steps.push(dt);
  }
  steps.sort((a,b)=>a-b);
  const monthly=rows[0]?.[0].length===7;
  const maxGap=monthly ? 32*86400000 : 1.6*steps[Math.floor((steps.length-1)/2)];
  const slope=points.map(([x,y],i)=>{
    if(!i || !Number.isFinite(y)) return null;
    const [prev,value]=points[i-1], dt=x-prev;
    return Number.isFinite(value) && dt>0 && dt<=maxGap ? (y-value)/dt : null;
  });
  function tangent(a,b){
    if(a===null || a===undefined) return b;
    if(b===null || b===undefined) return a;
    return Math.sign(a)===Math.sign(b) ? Math.sign(a)*Math.min(Math.abs(a),Math.abs(b)) : 0;
  }
  const segments=[];
  for(let i=1;i<points.length;i++){
    if(slope[i]===null) continue;
    const [x,y]=points[i-1], [end,z]=points[i], third=(end-x)/3;
    segments.push([x,y,x+third,y+third*tangent(slope[i-1],slope[i]),
      end-third,z-third*tangent(slope[i],slope[i+1]),end,z]);
  }
  return segments;
}

// Ordinary least squares with one vote per reported dot. Centre the running
// sums on the sample means so a short interval far from the Unix epoch is stable.
export function bestFit(rows, column) {
  let origin, first, last, count=0, meanTime=0, meanValue=0, variance=0, covariance=0;
  for (const [label, readings] of rows) {
    const value=readings[column];
    if (!Number.isFinite(value)) continue;
    const time=chartTime(label);
    if (!Number.isFinite(time)) continue;
    origin ??= time;
    if (!first || time<first.time) first={label,time};
    if (!last || time>last.time) last={label,time};
    const t=time-origin, dt=t-meanTime, dv=value-meanValue;
    count++;
    meanTime+=dt/count;
    meanValue+=dv/count;
    variance+=dt*(t-meanTime);
    covariance+=dt*(value-meanValue);
  }
  if (!(variance>0)) return null;
  const predict=time=>meanValue+(time-origin-meanTime)*(covariance/variance);
  return {count, start:first.label, end:last.label, from:predict(first.time), to:predict(last.time)};
}

export function csv(rows, columns, flags, credit="") {
  const cell = value => '"' + String(value ?? "").replaceAll('"', '""') + '"';
  const headers=flags ? columns.flatMap(c=>[c,c+" status"]) : columns;
  return [["Observation", ...headers, ...(credit ? ["Attribution"] : [])], ...rows.map(([when, values]) =>
    [when, ...(flags ? values.flatMap((v,i)=>[v,flags[when]?.[i]]) : values), ...(credit ? [credit] : [])])]
    .map(row => row.map(cell).join(",")).join("\r\n");
}

export function landmarks(rows,column) {
  const sorted=rows.map(([when,values],index)=>({when,index,value:values[column]}))
    .filter(r=>Number.isFinite(r.value)).sort((a,b)=>a.value-b.value);
  if(!sorted.length)return [];
  return [['Low',0],['Lower quarter',.25],['Middle',.5],['Upper quarter',.75],['High',1]].map(([label,q])=>{
    const point=sorted[Math.round(q*(sorted.length-1))];
    return {label,...sorted.find(r=>r.value===point.value)};
  });
}
