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

export function csv(rows, columns, flags, credit="") {
  const cell = value => '"' + String(value ?? "").replaceAll('"', '""') + '"';
  const headers=flags ? columns.flatMap(c=>[c,c+" status"]) : columns;
  return [["Observation", ...headers, ...(credit ? ["Attribution"] : [])], ...rows.map(([when, values]) =>
    [when, ...(flags ? values.flatMap((v,i)=>[v,flags[when]?.[i]]) : values), ...(credit ? [credit] : [])])]
    .map(row => row.map(cell).join(",")).join("\r\n");
}
